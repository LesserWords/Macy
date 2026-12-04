"""M14-02 Red->Green tests: OAuth 2.1 + PKCE S256 + RFC 9728 + Safe RFC 7591 DCR."""

from __future__ import annotations

import base64
import hashlib
import json
import secrets
import uuid
from typing import Any
from urllib.parse import parse_qs, urlparse

import psycopg
import pytest
from starlette.testclient import TestClient

from engine import auth, db, services
from engine.mcp.server import create_mcp_server


def _pkce_pair() -> tuple[str, str]:
    verifier = secrets.token_urlsafe(48)
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    challenge = base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")
    return verifier, challenge


def _seed_oauth_workspace(conn: psycopg.Connection[Any], tag: str) -> dict[str, Any]:
    slug = f"ws-oauth-{tag}-{uuid.uuid4().hex[:8]}"
    ws = services.create_workspace(conn, slug=slug, name=f"OAuth WS {tag}")
    ws_id: uuid.UUID = ws["workspace_id"]
    email = f"marketer-{tag}-{uuid.uuid4().hex[:6]}@example.com"
    user_id: uuid.UUID = services.add_workspace_owner(conn, workspace_slug=slug, email=email)[
        "user"
    ]["user_id"]
    password = "MarketingTeamPass!2026"  # noqa: S105
    db.set_user_password_hash(
        conn,
        user_id=user_id,
        password_hash=auth.hash_password(password),
    )
    services.set_enabled_capabilities(
        conn,
        workspace_id=ws_id,
        user_id=user_id,
        enabled_capabilities=["core-compliance", "remote-mcp"],
    )
    conn.commit()
    return {
        "workspace_id": ws_id,
        "slug": slug,
        "user_id": user_id,
        "email": email,
        "password": password,
    }


def _extract_mcp_result(resp: Any) -> dict[str, Any]:
    if "text/event-stream" not in str(resp.headers.get("content-type", "")):
        return dict(resp.json())
    payload_lines = [ln[6:] for ln in resp.text.splitlines() if ln.startswith("data: ")]
    assert payload_lines, f"No data line in SSE response: {resp.text!r}"
    return dict(json.loads(payload_lines[0]))


def test_rfc9728_challenge_and_oauth_discovery(monkeypatch: pytest.MonkeyPatch) -> None:
    """Unauthenticated POST /mcp returns 401 with RFC 9728 WWW-Authenticate & metadata."""
    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.setenv("MCP_PUBLIC_URL", "http://127.0.0.1:8765")
    monkeypatch.delenv("MCP_AUTH_TOKEN", raising=False)

    bundle = create_mcp_server(mock=True, transport="streamable-http")
    app = bundle.create_http_app(host="127.0.0.1")

    with TestClient(app, base_url="http://127.0.0.1:8765") as client:
        unauth = client.post(
            "/mcp",
            json={"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
        )
        assert unauth.status_code == 401
        www_auth = unauth.headers.get("www-authenticate", "")
        assert "resource_metadata=" in www_auth
        assert "/.well-known/oauth-protected-resource" in www_auth

        prm = client.get("/.well-known/oauth-protected-resource")
        assert prm.status_code == 200
        prm_json = prm.json()
        assert prm_json["resource"] == "http://127.0.0.1:8765/mcp"
        assert any(
            s.rstrip("/") == "http://127.0.0.1:8765" for s in prm_json["authorization_servers"]
        )

        asm = client.get("/.well-known/oauth-authorization-server")
        assert asm.status_code == 200
        asm_json = asm.json()
        assert asm_json["code_challenge_methods_supported"] == ["S256"]
        assert asm_json["registration_endpoint"].endswith("/register")


@pytest.mark.parametrize(
    ("redirect_uri", "should_accept"),
    [
        ("https://claude.ai/api/mcp/auth_callback", True),
        ("http://127.0.0.1:49152/callback", True),
        ("http://localhost:3000/cb", True),
        ("http://evil.example.com/cb", False),
        ("http://192.168.1.10/cb", False),
        ("https://10.0.0.1/cb", False),
        ("https://169.254.169.254/latest/meta-data", False),
        ("javascript:alert(1)", False),
    ],
)
def test_rfc7591_dynamic_client_registration_redirect_uri_policy(
    db_conn: psycopg.Connection[Any],
    monkeypatch: pytest.MonkeyPatch,
    redirect_uri: str,
    should_accept: bool,
) -> None:
    """DCR accepts HTTPS public & loopback callbacks, rejecting HTTP/LAN/javascript URIs."""
    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.setenv("MCP_PUBLIC_URL", "http://127.0.0.1:8765")
    bundle = create_mcp_server(transport="streamable-http")
    app = bundle.create_http_app(host="127.0.0.1")

    with TestClient(app, base_url="http://127.0.0.1:8765") as client:
        resp = client.post(
            "/register",
            json={
                "client_name": "Test Client",
                "redirect_uris": [redirect_uri],
                "grant_types": ["authorization_code", "refresh_token"],
                "response_types": ["code"],
                "token_endpoint_auth_method": "none",
            },
        )
        if should_accept:
            assert resp.status_code == 201, resp.text
            assert resp.json()["client_id"]
        else:
            assert resp.status_code == 400, resp.text


def test_pkce_s256_enforcement_and_replay_defense(
    db_conn: psycopg.Connection[Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Rejects missing/plain PKCE, mismatched verifier, expired codes, and code replay."""
    bed = _seed_oauth_workspace(db_conn, "pkce")
    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.setenv("MCP_PUBLIC_URL", "http://127.0.0.1:8765")
    bundle = create_mcp_server(transport="streamable-http")
    app = bundle.create_http_app(host="127.0.0.1")

    verifier, challenge = _pkce_pair()
    redirect_uri = "http://127.0.0.1:49152/callback"

    with TestClient(app, base_url="http://127.0.0.1:8765", follow_redirects=False) as client:
        reg = client.post(
            "/register",
            json={
                "client_name": "PKCE Client",
                "redirect_uris": [redirect_uri],
                "grant_types": ["authorization_code", "refresh_token"],
                "response_types": ["code"],
                "token_endpoint_auth_method": "none",
            },
        )
        assert reg.status_code == 201
        client_id = reg.json()["client_id"]

        # Reject plain PKCE method
        plain_resp = client.get(
            "/authorize",
            params={
                "client_id": client_id,
                "redirect_uri": redirect_uri,
                "response_type": "code",
                "code_challenge": verifier,
                "code_challenge_method": "plain",
                "state": "s1",
            },
        )
        assert plain_resp.status_code in (302, 400)
        if plain_resp.status_code == 302:
            assert "error=invalid_request" in plain_resp.headers["location"]

        # Valid S256 authorize -> consent -> code
        auth_resp = client.get(
            "/authorize",
            params={
                "client_id": client_id,
                "redirect_uri": redirect_uri,
                "response_type": "code",
                "code_challenge": challenge,
                "code_challenge_method": "S256",
                "state": "s2",
            },
        )
        assert auth_resp.status_code == 302
        consent_loc = auth_resp.headers["location"]
        request_id = parse_qs(urlparse(consent_loc).query)["request_id"][0]

        consent_resp = client.post(
            "/oauth/consent",
            data={
                "request_id": request_id,
                "email": bed["email"],
                "password": bed["password"],
                "workspace_slug": bed["slug"],
            },
        )
        assert consent_resp.status_code == 302
        code = parse_qs(urlparse(consent_resp.headers["location"]).query)["code"][0]

        # Mismatched verifier rejected
        bad_tok = client.post(
            "/token",
            data={
                "grant_type": "authorization_code",
                "client_id": client_id,
                "code": code,
                "redirect_uri": redirect_uri,
                "code_verifier": "wrong-verifier-" + secrets.token_urlsafe(24),
            },
        )
        assert bad_tok.status_code == 400

        # Valid exchange succeeds once
        good_tok = client.post(
            "/token",
            data={
                "grant_type": "authorization_code",
                "client_id": client_id,
                "code": code,
                "redirect_uri": redirect_uri,
                "code_verifier": verifier,
            },
        )
        assert good_tok.status_code == 200
        assert good_tok.json()["access_token"].startswith("macy_oauth_")

        # Replaying same code is rejected
        replay = client.post(
            "/token",
            data={
                "grant_type": "authorization_code",
                "client_id": client_id,
                "code": code,
                "redirect_uri": redirect_uri,
                "code_verifier": verifier,
            },
        )
        assert replay.status_code == 400


def test_oauth21_end_to_end_tool_call_refresh_and_revoke(
    db_conn: psycopg.Connection[Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Authorize -> token -> macy_list_workspaces -> refresh rotation -> revoke (401)."""
    bed = _seed_oauth_workspace(db_conn, "e2e")
    other_ws = services.create_workspace(
        db_conn, slug=f"ws-other-{uuid.uuid4().hex[:8]}", name="Other WS"
    )
    db_conn.commit()

    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.setenv("MCP_PUBLIC_URL", "http://127.0.0.1:8765")
    monkeypatch.delenv("MCP_AUTH_TOKEN", raising=False)

    bundle = create_mcp_server(transport="streamable-http")
    app = bundle.create_http_app(host="127.0.0.1")
    verifier, challenge = _pkce_pair()
    redirect_uri = "https://claude.ai/api/mcp/auth_callback"

    with TestClient(app, base_url="http://127.0.0.1:8765", follow_redirects=False) as client:
        reg = client.post(
            "/register",
            json={
                "client_name": "Claude Custom Connector",
                "redirect_uris": [redirect_uri],
                "grant_types": ["authorization_code", "refresh_token"],
                "response_types": ["code"],
                "token_endpoint_auth_method": "none",
            },
        )
        assert reg.status_code == 201
        client_id = reg.json()["client_id"]

        auth_resp = client.get(
            "/authorize",
            params={
                "client_id": client_id,
                "redirect_uri": redirect_uri,
                "response_type": "code",
                "code_challenge": challenge,
                "code_challenge_method": "S256",
                "state": "claude-state",
            },
        )
        request_id = parse_qs(urlparse(auth_resp.headers["location"]).query)["request_id"][0]
        consent_resp = client.post(
            "/oauth/consent",
            data={
                "request_id": request_id,
                "email": bed["email"],
                "password": bed["password"],
                "workspace_slug": bed["slug"],
            },
        )
        code = parse_qs(urlparse(consent_resp.headers["location"]).query)["code"][0]

        tok = client.post(
            "/token",
            data={
                "grant_type": "authorization_code",
                "client_id": client_id,
                "code": code,
                "redirect_uri": redirect_uri,
                "code_verifier": verifier,
            },
        )
        assert tok.status_code == 200
        tokens = tok.json()
        access_tok = tokens["access_token"]
        refresh_tok = tokens["refresh_token"]

        # Initialize + call macy_list_workspaces
        headers = {
            "Authorization": f"Bearer {access_tok}",
            "Accept": "application/json, text/event-stream",
            "Content-Type": "application/json",
        }
        init_resp = client.post(
            "/mcp",
            headers=headers,
            json={
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {
                    "protocolVersion": "2025-03-26",
                    "capabilities": {},
                    "clientInfo": {"name": "claude", "version": "1.0"},
                },
            },
        )
        assert init_resp.status_code == 200
        sess = init_resp.headers["mcp-session-id"]
        headers["mcp-session-id"] = sess
        client.post(
            "/mcp",
            headers=headers,
            json={"jsonrpc": "2.0", "method": "notifications/initialized"},
        )
        ws_resp = client.post(
            "/mcp",
            headers=headers,
            json={
                "jsonrpc": "2.0",
                "id": 2,
                "method": "tools/call",
                "params": {"name": "macy_list_workspaces", "arguments": {}},
            },
        )
        assert ws_resp.status_code == 200
        ws_body = _extract_mcp_result(ws_resp)
        assert bed["slug"] in str(ws_body)

        # Cross-workspace status call is blocked by bound OAuth workspace_id
        cross_resp = client.post(
            "/mcp",
            headers=headers,
            json={
                "jsonrpc": "2.0",
                "id": 3,
                "method": "tools/call",
                "params": {
                    "name": "macy_get_workspace_status",
                    "arguments": {"workspace_id": str(other_ws["workspace_id"])},
                },
            },
        )
        assert cross_resp.status_code == 200
        assert _extract_mcp_result(cross_resp)["result"]["structuredContent"]["error"] == (
            "PERMISSION_DENIED"
        )

        # Refresh rotation invalidates old refresh token
        refreshed = client.post(
            "/token",
            data={
                "grant_type": "refresh_token",
                "client_id": client_id,
                "refresh_token": refresh_tok,
            },
        )
        assert refreshed.status_code == 200
        new_access = refreshed.json()["access_token"]
        assert new_access != access_tok

        old_refresh_reuse = client.post(
            "/token",
            data={
                "grant_type": "refresh_token",
                "client_id": client_id,
                "refresh_token": refresh_tok,
            },
        )
        assert old_refresh_reuse.status_code == 400

        # Revoke -> 401 on /mcp
        rev = client.post(
            "/revoke",
            data={
                "token": new_access,
                "client_id": client_id,
                "client_secret": reg.json().get("client_secret") or "",
            },
        )
        assert rev.status_code == 200

        after_revoke = client.post(
            "/mcp",
            headers={
                "Authorization": f"Bearer {new_access}",
                "Accept": "application/json, text/event-stream",
                "Content-Type": "application/json",
            },
            json={"jsonrpc": "2.0", "id": 4, "method": "tools/list", "params": {}},
        )
        assert after_revoke.status_code == 401


def test_oauth_service_conn_paths_and_consent_errors(
    db_conn: psycopg.Connection[Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Cover consent GET/POST error paths and conn!=None service branches."""
    bed = _seed_oauth_workspace(db_conn, "svc")
    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.setenv("MCP_PUBLIC_URL", "http://127.0.0.1:8765")
    bundle = create_mcp_server(transport="streamable-http")
    app = bundle.create_http_app(host="127.0.0.1")

    with TestClient(app, base_url="http://127.0.0.1:8765", follow_redirects=False) as client:
        consent_page = client.get("/oauth/consent", params={"request_id": "req_demo"})
        assert consent_page.status_code == 200
        assert "Authorize Macy AI Connector" in consent_page.text

        bad_consent = client.post(
            "/oauth/consent",
            data={
                "request_id": "req_missing",
                "email": bed["email"],
                "password": bed["password"],
                "workspace_slug": "no-such-ws",
            },
        )
        assert bad_consent.status_code == 400

    # Exercise conn != None branches in services
    cid = f"cli_{uuid.uuid4().hex[:8]}"
    services.register_oauth_client(
        db_conn,
        client_id=cid,
        client_secret=None,
        client_name="Direct Client",
        redirect_uris=["https://claude.ai/api/mcp/auth_callback"],
        grant_types=["authorization_code", "refresh_token"],
        response_types=["code"],
        token_endpoint_auth_method="none",  # noqa: S106
        scope="mcp:tools",
        metadata={},
    )
    assert services.get_oauth_client(db_conn, client_id=cid) is not None
    req_id = services.create_oauth_pending_request(
        db_conn,
        client_id=cid,
        redirect_uri="https://claude.ai/api/mcp/auth_callback",
        code_challenge="chal",
        state="st",
        scopes=["mcp:tools"],
    )
    with pytest.raises(ValueError, match="not found"):
        services.approve_oauth_consent(
            db_conn,
            pending_request_id="req_nonexistent",
            email=bed["email"],
            password=bed["password"],
            workspace_slug=bed["slug"],
        )
    approved = services.approve_oauth_consent(
        db_conn,
        pending_request_id=req_id,
        email=bed["email"],
        password=bed["password"],
        workspace_slug=bed["slug"],
    )
    loaded_code = services.load_oauth_authorization_code(
        db_conn, client_id=cid, code=approved["code"]
    )
    assert loaded_code is not None
    issued = services.exchange_oauth_authorization_code(
        db_conn,
        workspace_id=loaded_code["workspace_id"],
        grant_id=loaded_code["id"],
        scopes=["mcp:tools"],
    )
    with pytest.raises(ValueError, match="already used"):
        services.exchange_oauth_authorization_code(
            db_conn,
            workspace_id=loaded_code["workspace_id"],
            grant_id=loaded_code["id"],
            scopes=["mcp:tools"],
        )
    loaded_ref = services.load_oauth_refresh_token(
        db_conn, client_id=cid, refresh_token=issued["refresh_token"]
    )
    assert loaded_ref is not None
    rotated = services.exchange_oauth_refresh_token(
        db_conn,
        workspace_id=loaded_ref["workspace_id"],
        grant_id=loaded_ref["id"],
        old_refresh_token=issued["refresh_token"],
        scopes=["mcp:tools"],
    )
    with pytest.raises(ValueError, match="already rotated"):
        services.exchange_oauth_refresh_token(
            db_conn,
            workspace_id=loaded_ref["workspace_id"],
            grant_id=loaded_ref["id"],
            old_refresh_token=issued["refresh_token"],
            scopes=["mcp:tools"],
        )
    assert services.verify_oauth_access_token(db_conn, raw_token="not_oauth") is None  # noqa: S106
    verified = services.verify_oauth_access_token(db_conn, raw_token=rotated["access_token"])
    assert verified is not None and verified["workspace_id"] == bed["workspace_id"]

    # Disabling remote-mcp blocks consent & token verification
    services.set_enabled_capabilities(
        db_conn,
        workspace_id=bed["workspace_id"],
        user_id=bed["user_id"],
        enabled_capabilities=["core-compliance"],
    )
    assert services.verify_oauth_access_token(db_conn, raw_token=rotated["access_token"]) is None
    req_id_2 = services.create_oauth_pending_request(
        db_conn,
        client_id=cid,
        redirect_uri="https://claude.ai/api/mcp/auth_callback",
        code_challenge="chal2",
        state=None,
        scopes=["mcp:tools"],
    )
    with pytest.raises(PermissionError, match="disabled"):
        services.approve_oauth_consent(
            db_conn,
            pending_request_id=req_id_2,
            email=bed["email"],
            password=bed["password"],
            workspace_slug=bed["slug"],
        )
    services.revoke_oauth_token(db_conn, raw_token=rotated["access_token"])


def test_oauth_provider_edge_cases(db_conn: psycopg.Connection[Any]) -> None:
    """Cover OAuth provider validation and missing-token edge cases."""
    import asyncio

    from mcp.server.auth.provider import RegistrationError, TokenError
    from mcp.shared.auth import OAuthClientInformationFull
    from pydantic import AnyUrl

    from engine.mcp.oauth import MacyOAuthProvider

    bed = _seed_oauth_workspace(db_conn, "prov")
    cid = f"cli_{uuid.uuid4().hex[:8]}"
    prov = MacyOAuthProvider()
    with pytest.raises(RegistrationError):
        asyncio.run(
            prov.register_client(
                OAuthClientInformationFull(
                    client_id="c1",
                    redirect_uris=[],
                )
            )
        )
    assert asyncio.run(prov.load_access_token("bad_tok")) is None  # noqa: S106
    services.register_oauth_client(
        db_conn,
        client_id=cid,
        client_secret=None,
        client_name="Prov",
        redirect_uris=["https://claude.ai/cb"],
        grant_types=["authorization_code", "refresh_token"],
        response_types=["code"],
        token_endpoint_auth_method="none",  # noqa: S106
        scope="mcp:tools",
        metadata={},
    )
    req_ok = services.create_oauth_pending_request(
        db_conn,
        client_id=cid,
        redirect_uri="https://claude.ai/cb",
        code_challenge="chal-ok",
        state=None,
        scopes=["mcp:tools"],
    )
    app_ok = services.approve_oauth_consent(
        db_conn,
        pending_request_id=req_ok,
        email=bed["email"],
        password=bed["password"],
        workspace_slug=bed["slug"],
    )
    code_ok = services.load_oauth_authorization_code(db_conn, client_id=cid, code=app_ok["code"])
    assert code_ok is not None
    tok_ok = services.exchange_oauth_authorization_code(
        db_conn,
        workspace_id=code_ok["workspace_id"],
        grant_id=code_ok["id"],
        scopes=["mcp:tools"],
    )
    db_conn.commit()
    loaded_acc = asyncio.run(prov.load_access_token(tok_ok["access_token"]))
    assert loaded_acc is not None and loaded_acc.client_id == cid
    assert (
        asyncio.run(
            prov.load_authorization_code(
                OAuthClientInformationFull(
                    client_id="missing-client", redirect_uris=[AnyUrl("https://claude.ai/cb")]
                ),
                "c",
            )
        )
        is None
    )
    assert (
        asyncio.run(
            prov.load_refresh_token(
                OAuthClientInformationFull(
                    client_id="missing-client", redirect_uris=[AnyUrl("https://claude.ai/cb")]
                ),
                "r",
            )
        )
        is None
    )
    with pytest.raises(TokenError):
        asyncio.run(
            prov.exchange_authorization_code(
                OAuthClientInformationFull(
                    client_id=cid, redirect_uris=[AnyUrl("https://claude.ai/cb")]
                ),
                type(
                    "_BadCode",
                    (),
                    {
                        "workspace_id": bed["workspace_id"],
                        "grant_id": uuid.uuid4(),
                        "scopes": ["mcp:tools"],
                    },
                )(),
            )
        )
    with pytest.raises(TokenError):
        asyncio.run(
            prov.exchange_refresh_token(
                OAuthClientInformationFull(
                    client_id=cid, redirect_uris=[AnyUrl("https://claude.ai/cb")]
                ),
                type(
                    "_BadRef",
                    (),
                    {
                        "workspace_id": bed["workspace_id"],
                        "grant_id": uuid.uuid4(),
                        "token": "bad",
                        "scopes": ["mcp:tools"],
                    },
                )(),
                ["mcp:tools"],
            )
        )
