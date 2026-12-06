"""M14-01 Red->Green tests: remote-mcp capability, user_mcp_tokens, and RBAC TokenVerifier."""

from __future__ import annotations

import hashlib
import json
import sys
import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

import psycopg
import pytest
from starlette.testclient import TestClient

from engine import capabilities, db, services
from engine.mcp.auth import resolve_http_actor
from engine.mcp.errors import MCPError, MCPErrorCode
from engine.mcp.server import create_mcp_server


def _seed_remote_mcp_workspace(conn: psycopg.Connection[Any], tag: str) -> dict[str, Any]:
    slug = f"ws-mcp-{tag}-{uuid.uuid4().hex[:8]}"
    ws = services.create_workspace(conn, slug=slug, name=f"MCP WS {tag}")
    ws_id: uuid.UUID = ws["workspace_id"]
    admin_email = f"admin-{tag}-{uuid.uuid4().hex[:6]}@example.com"
    editor_email = f"editor-{tag}-{uuid.uuid4().hex[:6]}@example.com"
    viewer_email = f"viewer-{tag}-{uuid.uuid4().hex[:6]}@example.com"

    admin_id: uuid.UUID = services.add_workspace_owner(
        conn, workspace_slug=slug, email=admin_email
    )["user"]["user_id"]
    editor_id: uuid.UUID = db.create_or_get_user(conn, email=editor_email, name="Editor")["user_id"]
    viewer_id: uuid.UUID = db.create_or_get_user(conn, email=viewer_email, name="Viewer")["user_id"]
    db.create_membership(conn, workspace_id=ws_id, user_id=editor_id, role="editor")
    db.create_membership(conn, workspace_id=ws_id, user_id=viewer_id, role="viewer")

    services.set_enabled_capabilities(
        conn,
        workspace_id=ws_id,
        user_id=admin_id,
        enabled_capabilities=[
            "core-compliance",
            "editorial-pipeline",
            "team-collab",
            "remote-mcp",
        ],
    )
    return {
        "workspace_id": ws_id,
        "slug": slug,
        "admin_id": admin_id,
        "admin_email": admin_email,
        "editor_id": editor_id,
        "editor_email": editor_email,
        "viewer_id": viewer_id,
        "viewer_email": viewer_email,
    }


def _seed_scored_opportunities(
    conn: psycopg.Connection[Any],
    *,
    ws_id: uuid.UUID,
    user_id: uuid.UUID,
    count: int = 2,
) -> list[uuid.UUID]:
    now = datetime.now(UTC)
    camp = services.save_campaign(
        conn,
        workspace_id=ws_id,
        user_id=user_id,
        name="MCP RBAC Campaign",
        locale="en-US",
        market="US",
        articles_per_week=1,
        schedule_cron="0 9 * * 1",
        monthly_cap_usd=Decimal("50.00"),
        run_cap_usd=Decimal("10.00"),
    )
    run_id = db.create_run(
        conn,
        workspace_id=ws_id,
        campaign_id=camp["id"],
        trigger="manual",
        status="completed",
        window_start=now - timedelta(days=7),
        window_end=now,
        run_cap_usd=Decimal("10.00"),
        code_version="v0.4.0",
        pack_version="general-v1",
        created_by=user_id,
    )
    src = db.create_source(
        conn,
        workspace_id=ws_id,
        industry_pack="general",
        name="MCP Source",
        domain="mcp-rbac.example.com",
        url="https://mcp-rbac.example.com",
        fetch_mode="feed",
        feed_url="https://mcp-rbac.example.com/rss",
        tier=1,
        role="news",
        locales=["en-US"],
        topics=["marketing"],
        enabled=True,
    )
    opp_ids: list[uuid.UUID] = []
    for idx in range(1, count + 1):
        doc_url = f"https://mcp-rbac.example.com/item-{idx}"
        doc = db.upsert_document(
            conn,
            workspace_id=ws_id,
            source_id=src["id"],
            url=doc_url,
            canonical_url=doc_url,
            title=f"MCP Item {idx}",
            date_status="verified",
            fetch_status="ok",
            meta={"source_role": "news"},
        )
        headline_payload: dict[str, Any] = {"headline": f"MCP Headline {idx}"}
        rr = db.upsert_research_record(
            conn,
            workspace_id=ws_id,
            run_id=run_id,
            document_id=doc["id"],
            status="verified",
            schema_version=1,
            payload=headline_payload,
        )
        opp_scores = {"relevance": 85, "freshness": 85, "authority": 85, "trend": 85}
        opp = db.upsert_opportunity(
            conn,
            workspace_id=ws_id,
            run_id=run_id,
            record_id=rr["id"],
            scores=opp_scores,
            total=Decimal("85.00"),
            rank=idx,
            funnel_stage="tofu",
            confidence="high",
            angle=f"Angle {idx}",
            status="scored",
        )
        opp_ids.append(uuid.UUID(str(opp["id"])))
    return opp_ids


def _post_mcp_jsonrpc(
    client: TestClient,
    *,
    token: str,
    payload: dict[str, Any],
    session_id: str | None = None,
) -> Any:
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/json, text/event-stream",
        "Content-Type": "application/json",
    }
    if session_id is not None:
        headers["mcp-session-id"] = session_id
    return client.post("/mcp", json=payload, headers=headers)


def _extract_mcp_result(resp: Any) -> dict[str, Any]:
    ctype = str(resp.headers.get("content-type", ""))
    if "text/event-stream" in ctype:
        for line in resp.text.splitlines():
            if line.startswith("data: "):
                return dict(json.loads(line[6:]))
        raise AssertionError(f"No data line in SSE response: {resp.text!r}")
    return dict(resp.json())


def test_remote_mcp_capability_disabled_by_default_and_stateless_stdio_isolated(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Stateless stdio has zero DB/OAuth imports; remote-mcp defaults to disabled."""
    caps = capabilities.discover_capabilities()
    assert "remote-mcp" in caps
    remote_cap = capabilities.get_capability("remote-mcp")
    assert remote_cap.always_enabled is False
    assert remote_cap.default_enabled is False

    default_slugs = capabilities.normalize_enabled_capabilities(None)
    assert "remote-mcp" not in default_slugs

    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("MCP_AUTH_TOKEN", raising=False)
    monkeypatch.delenv("MCP_ACTOR_EMAIL", raising=False)

    before_modules = set(sys.modules)
    bundle = create_mcp_server(transport="stdio", stateless=True)
    assert bundle.stateless is True
    new_modules = set(sys.modules) - before_modules
    assert "psycopg" not in new_modules
    assert "engine.mcp.oauth" not in new_modules


def test_user_mcp_token_issuance_sha256_storage_and_events(
    db_conn: psycopg.Connection[Any],
) -> None:
    """create_user_mcp_token returns macy_pat_... once, stores SHA-256 hash, and logs an event."""
    bed = _seed_remote_mcp_workspace(db_conn, "hash")
    ws_id = bed["workspace_id"]
    editor_id = bed["editor_id"]

    created = services.create_user_mcp_token(
        db_conn,
        workspace_id=ws_id,
        user_id=editor_id,
        name="Cursor Laptop",
        actor_user_id=editor_id,
    )
    raw_token = str(created["token"])
    assert raw_token.startswith("macy_pat_")
    assert created["token_prefix"] == raw_token[:14]

    expected_hash = hashlib.sha256(raw_token.encode("utf-8")).hexdigest()
    row = db_conn.execute(
        "SELECT token_hash, token_prefix, revoked_at FROM user_mcp_tokens WHERE id = %s",
        (created["id"],),
    ).fetchone()
    assert row is not None
    assert row[0] == expected_hash
    assert row[0] != raw_token
    assert row[2] is None

    listed = services.list_user_mcp_tokens(db_conn, workspace_id=ws_id, user_id=editor_id)
    assert len(listed) == 1
    assert "token" not in listed[0]
    assert "token_hash" not in listed[0]
    assert listed[0]["name"] == "Cursor Laptop"

    evt = db_conn.execute(
        "SELECT type FROM events WHERE workspace_id = %s AND type = 'mcp_token.created'",
        (ws_id,),
    ).fetchone()
    assert evt is not None

    verified = services.verify_user_mcp_token(db_conn, raw_token=raw_token)
    assert verified is not None
    assert verified["user_id"] == editor_id
    assert verified["workspace_id"] == ws_id
    assert verified["role"] == "editor"


def test_http_per_user_pat_rbac_and_instant_revocation(
    db_conn: psycopg.Connection[Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Editor PAT can decide topics, viewer PAT gets PERMISSION_DENIED, revocation gives 401."""
    bed = _seed_remote_mcp_workspace(db_conn, "http")
    ws_id = bed["workspace_id"]
    admin_id = bed["admin_id"]
    editor_id = bed["editor_id"]
    viewer_id = bed["viewer_id"]

    opp_id, opp_id_2 = _seed_scored_opportunities(db_conn, ws_id=ws_id, user_id=admin_id, count=2)
    editor_tok = str(
        services.create_user_mcp_token(
            db_conn, workspace_id=ws_id, user_id=editor_id, name="Editor", actor_user_id=editor_id
        )["token"]
    )
    viewer_pat = services.create_user_mcp_token(
        db_conn, workspace_id=ws_id, user_id=viewer_id, name="Viewer", actor_user_id=viewer_id
    )
    viewer_tok = str(viewer_pat["token"])
    db_conn.commit()

    # Exercise conn=None managed-connection branches end-to-end
    standalone_tok = services.create_user_mcp_token(
        workspace_id=ws_id,
        user_id=editor_id,
        name="Standalone",
        actor_user_id=editor_id,
    )
    assert len(services.list_user_mcp_tokens(workspace_id=ws_id, user_id=editor_id)) >= 2
    services.revoke_user_mcp_token(
        workspace_id=ws_id,
        token_id=standalone_tok["id"],
        actor_user_id=editor_id,
    )

    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.delenv("MCP_AUTH_TOKEN", raising=False)
    monkeypatch.delenv("MCP_ACTOR_EMAIL", raising=False)

    bundle = create_mcp_server(transport="streamable-http")
    app = bundle.create_http_app(host="127.0.0.1")

    with TestClient(app, base_url="http://127.0.0.1:8765") as client:
        # Unauthenticated fails closed with 401
        unauth = client.post(
            "/mcp",
            json={"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
        )
        assert unauth.status_code == 401

        # Initialize editor session
        init_ed = _post_mcp_jsonrpc(
            client,
            token=editor_tok,
            payload={
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {
                    "protocolVersion": "2025-03-26",
                    "capabilities": {},
                    "clientInfo": {"name": "test-editor", "version": "1.0"},
                },
            },
        )
        assert init_ed.status_code == 200
        ed_session = init_ed.headers.get("mcp-session-id")
        _post_mcp_jsonrpc(
            client,
            token=editor_tok,
            session_id=ed_session,
            payload={"jsonrpc": "2.0", "method": "notifications/initialized"},
        )

        # Editor cannot override actor_email via resolve_http_actor
        decide_ed = _post_mcp_jsonrpc(
            client,
            token=editor_tok,
            session_id=ed_session,
            payload={
                "jsonrpc": "2.0",
                "id": 2,
                "method": "tools/call",
                "params": {
                    "name": "macy_decide_topic",
                    "arguments": {
                        "workspace_id": str(ws_id),
                        "opportunity_id": str(opp_id),
                        "decision": "approved",
                    },
                },
            },
        )
        assert decide_ed.status_code == 200
        ed_body = _extract_mcp_result(decide_ed)
        assert ed_body["result"]["isError"] is False

        # Viewer PAT gets PERMISSION_DENIED on macy_decide_topic
        init_vw = _post_mcp_jsonrpc(
            client,
            token=viewer_tok,
            payload={
                "jsonrpc": "2.0",
                "id": 10,
                "method": "initialize",
                "params": {
                    "protocolVersion": "2025-03-26",
                    "capabilities": {},
                    "clientInfo": {"name": "test-viewer", "version": "1.0"},
                },
            },
        )
        assert init_vw.status_code == 200
        vw_session = init_vw.headers.get("mcp-session-id")
        _post_mcp_jsonrpc(
            client,
            token=viewer_tok,
            session_id=vw_session,
            payload={"jsonrpc": "2.0", "method": "notifications/initialized"},
        )
        decide_vw = _post_mcp_jsonrpc(
            client,
            token=viewer_tok,
            session_id=vw_session,
            payload={
                "jsonrpc": "2.0",
                "id": 11,
                "method": "tools/call",
                "params": {
                    "name": "macy_decide_topic",
                    "arguments": {
                        "workspace_id": str(ws_id),
                        "opportunity_id": str(opp_id_2),
                        "decision": "rejected",
                    },
                },
            },
        )
        assert decide_vw.status_code == 200
        vw_body = _extract_mcp_result(decide_vw)
        assert vw_body["result"]["structuredContent"]["error"] == "PERMISSION_DENIED"

        # Instant revocation -> HTTP 401
        services.revoke_user_mcp_token(
            db_conn,
            workspace_id=ws_id,
            token_id=viewer_pat["id"],
            actor_user_id=viewer_id,
        )
        db_conn.commit()
        revoked_resp = _post_mcp_jsonrpc(
            client,
            token=viewer_tok,
            payload={"jsonrpc": "2.0", "id": 12, "method": "tools/list", "params": {}},
        )
        assert revoked_resp.status_code == 401

        # Membership removal -> HTTP 401
        services.remove_workspace_member(
            db_conn,
            workspace_id=ws_id,
            actor_user_id=admin_id,
            target_user_id=editor_id,
        )
        db_conn.commit()
        removed_resp = _post_mcp_jsonrpc(
            client,
            token=editor_tok,
            payload={"jsonrpc": "2.0", "id": 13, "method": "tools/list", "params": {}},
        )
        assert removed_resp.status_code == 401


def test_http_actor_cannot_override_pat_identity(db_conn: psycopg.Connection[Any]) -> None:
    """resolve_http_actor rejects conflicting actor_email or actor_user_id on PAT requests."""
    from engine.mcp.auth import _HTTP_PAT_ACTOR, ResolvedActor

    bed = _seed_remote_mcp_workspace(db_conn, "override")
    token = _HTTP_PAT_ACTOR.set(
        ResolvedActor(
            user_id=bed["editor_id"],
            email=bed["editor_email"],
            source="user_pat",
            workspace_id=bed["workspace_id"],
        )
    )
    try:
        with pytest.raises(MCPError) as exc_info:
            resolve_http_actor(
                bundle_lookup := type(
                    "_Lookup",
                    (),
                    {
                        "get_user_by_email": lambda self, email: None,
                        "get_user_by_id": lambda self, uid: None,
                        "get_workspace_owner_identity": lambda self, *, workspace_id: None,
                    },
                )(),
                tool_actor_email=bed["admin_email"],
            )
        assert exc_info.value.code == MCPErrorCode.PERMISSION_DENIED

        with pytest.raises(MCPError) as exc_uid:
            resolve_http_actor(bundle_lookup, tool_actor_user_id=bed["admin_id"])
        assert exc_uid.value.code == MCPErrorCode.PERMISSION_DENIED
    finally:
        _HTTP_PAT_ACTOR.reset(token)


def test_user_mcp_token_validation_and_capability_gate(
    db_conn: psycopg.Connection[Any],
) -> None:
    """Cover PAT validation, expiry, admin delegation, non-admin revoke, and capability gate."""
    from engine.mcp.auth import _HTTP_PAT_ACTOR, ResolvedActor, authorize_bundle_workspace

    bed = _seed_remote_mcp_workspace(db_conn, "edge")
    ws_id = bed["workspace_id"]
    admin_id = bed["admin_id"]
    editor_id = bed["editor_id"]
    viewer_id = bed["viewer_id"]

    with pytest.raises(ValueError, match="empty"):
        services.create_user_mcp_token(db_conn, workspace_id=ws_id, user_id=editor_id, name="   ")
    with pytest.raises(ValueError, match="between 1 and 365"):
        services.create_user_mcp_token(
            db_conn, workspace_id=ws_id, user_id=editor_id, name="BadTTL", expires_in_days=400
        )
    with pytest.raises(PermissionError):
        services.create_user_mcp_token(
            db_conn,
            workspace_id=ws_id,
            user_id=viewer_id,
            name="Escalation",
            actor_user_id=editor_id,
        )

    delegated = services.create_user_mcp_token(
        db_conn,
        workspace_id=ws_id,
        user_id=viewer_id,
        name="Admin Issued",
        actor_user_id=admin_id,
        expires_in_days=30,
    )
    assert delegated["expires_at"] is not None
    assert services.verify_user_mcp_token(db_conn, raw_token="not_a_pat") is None  # noqa: S106

    # Disabling remote-mcp immediately disables PAT verification
    services.set_enabled_capabilities(
        db_conn,
        workspace_id=ws_id,
        user_id=admin_id,
        enabled_capabilities=["core-compliance"],
    )
    assert services.verify_user_mcp_token(db_conn, raw_token=str(delegated["token"])) is None

    # Non-admin cannot revoke another member's token; admin can revoke any member's token
    with pytest.raises(ValueError, match="not found"):
        services.revoke_user_mcp_token(
            db_conn, workspace_id=ws_id, token_id=delegated["id"], actor_user_id=editor_id
        )
    revoked_by_admin = services.revoke_user_mcp_token(
        db_conn, workspace_id=ws_id, token_id=delegated["id"], actor_user_id=admin_id
    )
    assert revoked_by_admin["revoked_at"] is not None

    # Cross-workspace PAT rejection in authorize_bundle_workspace
    other_ws = uuid.uuid4()
    bundle = create_mcp_server(mock=True, transport="streamable-http")
    tok = _HTTP_PAT_ACTOR.set(
        ResolvedActor(
            user_id=editor_id,
            email=bed["editor_email"],
            source="user_pat",
            workspace_id=ws_id,
        )
    )
    try:
        with pytest.raises(MCPError) as exc_ws:
            authorize_bundle_workspace(bundle, workspace_id=str(other_ws))
        assert exc_ws.value.code == MCPErrorCode.PERMISSION_DENIED
    finally:
        _HTTP_PAT_ACTOR.reset(tok)
