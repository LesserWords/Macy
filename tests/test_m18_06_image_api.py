"""M18-06 S8a (#137): update_image_slot service, REST route and MCP tool (ADR-048)."""

from __future__ import annotations

import uuid
from typing import Any

import psycopg
import pytest
from psycopg.types.json import Jsonb
from starlette.testclient import TestClient

from engine import db, safe_http, services
from engine.mcp.errors import MCPErrorCode
from engine.mcp.server import create_mcp_server
from tests.test_m15_03_draft_studio_api import _bed, _login
from tests.test_mcp_research_gate1 import _call_mcp_tool

URL = "https://cdn.example.com/h.webp"
SLOTS = [
    {"id": "hero", "purpose": "hero", "prompt": "P hero", "alt_text": "A hero"},
    {"id": "chart", "purpose": "inline", "prompt": "P chart", "alt_text": "A chart"},
]


@pytest.fixture(autouse=True)
def _public_dns(monkeypatch: pytest.MonkeyPatch) -> None:
    """cdn.example.com resolves to a public IP; literal IPs keep the real check.

    Patching `socket.getaddrinfo` would also send the DB connection to that IP.
    """
    real = safe_http.resolve_and_validate_host
    monkeypatch.setattr(
        safe_http,
        "resolve_and_validate_host",
        lambda host: ["93.184.216.34"] if host == "cdn.example.com" else real(host),
    )


def _bed_with_slots(
    conn: psycopg.Connection[Any], tag: str, status: str = "pass"
) -> dict[str, Any]:
    bed = _bed(conn, tag)
    conn.execute(
        "UPDATE drafts SET status = %s, payload = payload || %s WHERE id = %s",
        (status, Jsonb({"image_slots": SLOTS}), bed["draft"]["id"]),
    )
    conn.commit()
    return bed


def _set(conn: psycopg.Connection[Any], bed: dict[str, Any], **kwargs: Any) -> dict[str, Any]:
    return services.update_image_slot(
        conn,
        workspace_id=bed["workspace_id"],
        draft_id=bed["draft"]["id"],
        user_id=bed["editor"]["user_id"],
        slot_id=kwargs.pop("slot_id", "hero"),
        **kwargs,
    )


def _row(conn: psycopg.Connection[Any], bed: dict[str, Any]) -> dict[str, Any]:
    row = db.get_draft(conn, workspace_id=bed["workspace_id"], draft_id=bed["draft"]["id"])
    assert row is not None
    return row


def test_asset_url_requires_public_https(db_conn: psycopg.Connection[Any]) -> None:
    bed = _bed_with_slots(db_conn, "url")
    for bad in ("http://cdn.example.com/h.webp", "https://10.0.0.5/h.webp", "ftp://x/h.png", ""):
        with pytest.raises(ValueError, match="asset_url"):
            _set(db_conn, bed, asset_url=bad)
    assert _row(db_conn, bed)["payload"]["image_slots"] == SLOTS
    out = _set(db_conn, bed, asset_url=URL)
    assert out["payload"]["image_slots"][0]["asset_url"] == URL
    assert out["payload"]["image_slots"][1] == SLOTS[1]


def test_asset_url_keeps_gate_state(db_conn: psycopg.Connection[Any]) -> None:
    for status in ("pass", "approved"):
        bed = _bed_with_slots(db_conn, f"gate-{status}", status)
        out = _set(db_conn, bed, slot_id="chart", asset_url=URL)
        assert out["status"] == status
        events = db.list_events(
            db_conn, workspace_id=bed["workspace_id"], event_type="draft.image_asset_set"
        )
        assert events[0]["actor_user_id"] == bed["editor"]["user_id"]
        assert events[0]["payload"]["slot_id"] == "chart"


def test_slot_text_follows_edit_rules(db_conn: psycopg.Connection[Any]) -> None:
    bed = _bed_with_slots(db_conn, "text")
    out = _set(db_conn, bed, alt_text="New alt")
    assert (out["status"], out["payload"]["image_slots"][0]["alt_text"]) == ("draft", "New alt")
    assert db.list_events(db_conn, workspace_id=bed["workspace_id"], event_type="draft.edited")
    approved = _bed_with_slots(db_conn, "text-appr", "approved")
    with pytest.raises(ValueError, match="cannot be edited"):
        _set(db_conn, approved, alt_text="Nope")
    row = _row(db_conn, approved)
    assert (row["status"], row["payload"]["image_slots"]) == ("approved", SLOTS)


def test_slot_update_guarded_by_status(db_conn: psycopg.Connection[Any]) -> None:
    for status in ("evaluating", "published", "declined"):
        bed = _bed_with_slots(db_conn, f"guard-{status}", status)
        with pytest.raises(ValueError, match="cannot be edited"):
            _set(db_conn, bed, asset_url=URL)
        assert _row(db_conn, bed)["payload"]["image_slots"] == SLOTS
    bed = _bed_with_slots(db_conn, "guard-slot")
    with pytest.raises(LookupError, match="slot"):
        _set(db_conn, bed, slot_id="missing", asset_url=URL)
    stale = db.update_image_slot_payload(
        db_conn,
        workspace_id=bed["workspace_id"],
        draft_id=bed["draft"]["id"],
        slot_id="hero",
        changes={"asset_url": URL},
        expected_status="approved",  # the status read was stale: the row is 'pass'
        allowed_statuses=("pass", "approved"),
        reset_status=False,
    )
    assert stale is None
    assert _row(db_conn, bed)["payload"]["image_slots"] == SLOTS


def test_slot_and_body_edits_both_survive(db_conn: psycopg.Connection[Any]) -> None:
    """Both writers merge in SQL, so a stale snapshot never overwrites the other write."""
    bed = _bed_with_slots(db_conn, "race", "draft")
    ws_id, draft_id = bed["workspace_id"], bed["draft"]["id"]
    _set(db_conn, bed, asset_url=URL)
    updated = db.update_draft_payload(
        db_conn, workspace_id=ws_id, draft_id=draft_id, changes={"body_md": "# New body"}
    )
    assert updated is not None
    assert "image_slots" in updated["payload"]
    assert updated["payload"]["body_md"] == "# New body"
    assert updated["payload"]["image_slots"][0]["asset_url"] == URL
    again = _set(db_conn, bed, slot_id="chart", alt_text="Chart alt")
    assert again["payload"]["body_md"] == "# New body"
    assert again["payload"]["image_slots"][0]["asset_url"] == URL


def test_slot_update_deny_cases(db_conn: psycopg.Connection[Any]) -> None:
    bed = _bed_with_slots(db_conn, "deny")
    with pytest.raises(LookupError, match="not found"):
        services.update_image_slot(
            db_conn,
            workspace_id=bed["workspace_id"],
            draft_id=uuid.uuid4(),
            user_id=bed["editor"]["user_id"],
            slot_id="hero",
            asset_url=URL,
        )
    other = _bed_with_slots(db_conn, "deny-other")
    with pytest.raises(LookupError, match="not found"):
        services.update_image_slot(
            db_conn,
            workspace_id=bed["workspace_id"],
            draft_id=other["draft"]["id"],
            user_id=bed["editor"]["user_id"],
            slot_id="hero",
            asset_url=URL,
        )
    assert _row(db_conn, other)["payload"]["image_slots"] == SLOTS
    with pytest.raises(ValueError, match="Nothing to change"):
        _set(db_conn, bed)
    with pytest.raises(ValueError, match="prompt cannot be empty"):
        _set(db_conn, bed, prompt="  ")
    db_conn.execute(
        """
        INSERT INTO drafts (workspace_id, id, brief_id, revision, status, prompt_version,
                            schema_version, payload)
        SELECT workspace_id, gen_random_uuid(), brief_id, revision + 1, 'draft', prompt_version,
               schema_version, payload
        FROM drafts WHERE id = %s
        """,
        (bed["draft"]["id"],),
    )
    with pytest.raises(ValueError, match="latest revision"):
        _set(db_conn, bed, asset_url=URL)
    assert _row(db_conn, bed)["payload"]["image_slots"] == SLOTS


def test_patch_cannot_change_slots(db_conn: psycopg.Connection[Any]) -> None:
    bed = _bed_with_slots(db_conn, "patch")
    with pytest.raises(ValueError, match="Only"):
        services.edit_draft(
            db_conn,
            workspace_id=bed["workspace_id"],
            draft_id=bed["draft"]["id"],
            user_id=bed["editor"]["user_id"],
            changes={"image_slots": []},
        )


def test_image_prompt_accept_uses_slot_rules(db_conn: psycopg.Connection[Any]) -> None:
    bed = _bed_with_slots(db_conn, "prompt")
    out = _set(db_conn, bed, slot_id="chart", prompt="Better prompt")
    assert (out["status"], out["payload"]["image_slots"][1]["prompt"]) == ("draft", "Better prompt")
    approved = _bed_with_slots(db_conn, "prompt-appr", "approved")
    with pytest.raises(ValueError, match="cannot be edited"):
        _set(db_conn, approved, slot_id="chart", prompt="Better prompt")


def test_viewer_cannot_change_image_slot(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    from engine.api.app import create_api_app

    monkeypatch.setenv("APP_ENV", "development")
    bed = _bed_with_slots(db_conn, "viewer")
    ws_id, draft_id = str(bed["workspace_id"]), bed["draft"]["id"]
    with TestClient(create_api_app()) as client:
        hdrs = _login(client, bed["viewer"]["email"])
        resp = client.put(
            f"/api/v1/drafts/{draft_id}/image-slots/hero",
            headers=hdrs,
            json={"workspace_id": ws_id, "asset_url": URL},
        )
        assert (resp.status_code, resp.json().get("code")) == (403, "PERMISSION_DENIED")
        hdrs = _login(client, bed["editor"]["email"])
        ok = client.put(
            f"/api/v1/drafts/{draft_id}/image-slots/hero",
            headers=hdrs,
            json={"workspace_id": ws_id, "asset_url": URL},
        )
        assert ok.status_code == 200
        assert ok.json()["draft"]["image_slots"][0]["asset_url"] == URL
        bad = client.put(
            f"/api/v1/drafts/{draft_id}/image-slots/hero",
            headers=hdrs,
            json={"workspace_id": ws_id, "asset_url": "http://cdn.example.com/x.png"},
        )
        assert bad.status_code == 400


def test_mcp_set_image_asset(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("APP_ENV", "development")
    bed = _bed_with_slots(db_conn, "mcp")
    bundle = create_mcp_server(mock=False, transport="stdio")
    args = {
        "workspace_id": str(bed["workspace_id"]),
        "draft_id": str(bed["draft"]["id"]),
        "slot_id": "chart",
        "asset_url": URL,
    }
    denied = _call_mcp_tool(
        bundle, "macy_set_image_asset", {**args, "actor_email": bed["viewer"]["email"]}
    )
    assert denied.get("error") == MCPErrorCode.PERMISSION_DENIED.value
    ok = _call_mcp_tool(
        bundle, "macy_set_image_asset", {**args, "actor_email": bed["editor"]["email"]}
    )
    assert ok["ok"] is True
    row = _row(db_conn, bed)
    assert row["status"] == "pass"
    assert row["payload"]["image_slots"][1]["asset_url"] == URL
    assert uuid.UUID(str(ok["draft_id"])) == bed["draft"]["id"]


def test_mock_mcp_set_image_asset(monkeypatch: pytest.MonkeyPatch) -> None:
    from engine.mcp.mock_store import DEMO_WS_ID, MockStore

    monkeypatch.setenv("APP_ENV", "development")
    bundle = create_mcp_server(mock=True, transport="stdio")
    assert isinstance(bundle.store, MockStore)
    queue = _call_mcp_tool(
        bundle,
        "macy_list_drafts_awaiting_approval",
        {"workspace_id": str(DEMO_WS_ID), "actor_email": "owner@example.com"},
    )
    draft_id = queue["drafts"][0]["id"]
    bundle.store._drafts[uuid.UUID(draft_id)]["payload"]["image_slots"] = [dict(SLOTS[0])]
    args = {
        "workspace_id": str(DEMO_WS_ID),
        "draft_id": draft_id,
        "slot_id": "hero",
        "actor_email": "editor@example.com",
    }
    for bad in ({"asset_url": "http://x/h.png"}, {"asset_url": URL, "slot_id": "nope"}):
        assert _call_mcp_tool(bundle, "macy_set_image_asset", {**args, **bad}).get("error")
    ok = _call_mcp_tool(bundle, "macy_set_image_asset", {**args, "asset_url": URL})
    assert ok["ok"] is True
    stored = bundle.store._drafts[uuid.UUID(draft_id)]["payload"]["image_slots"][0]
    assert stored["asset_url"] == URL


def test_cli_image_asset(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from engine import cli

    draft_id = uuid.uuid4()
    calls: list[dict[str, Any]] = []

    def fake_update(**kwargs: Any) -> dict[str, Any]:
        calls.append(kwargs)
        if kwargs["asset_url"].startswith("http:"):
            msg = "asset_url must be a public https address"
            raise ValueError(msg)
        return {"id": kwargs["draft_id"], "status": "pass"}

    monkeypatch.setattr(
        cli, "_resolve_workspace_and_owner", lambda _w: (uuid.uuid4(), uuid.uuid4())
    )
    monkeypatch.setattr(services, "update_image_slot", fake_update)
    base = ["image-asset", "--workspace", "w", "--draft-id", str(draft_id), "--slot-id", "hero"]
    assert cli.main([*base, "--asset-url", URL, "--json"]) == 0
    assert calls
    assert calls[0]["slot_id"] == "hero"
    assert str(draft_id) in capsys.readouterr().out
    assert cli.main([*base, "--asset-url", "http://x/h.png"]) == 1
    assert "public https" in capsys.readouterr().err
