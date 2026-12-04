"""M14-03 Offline E2E: RFC 9728 discovery -> PKCE login -> macy_audit_url as editor."""

from __future__ import annotations

import uuid
from typing import Any
from unittest.mock import patch
from urllib.parse import parse_qs, urlparse

import psycopg
import pytest
from starlette.testclient import TestClient

from engine import auth, db, services
from engine.mcp.server import create_mcp_server
from tests.test_m14_02_mcp_oauth21 import _extract_mcp_result, _pkce_pair


def _complete_pkce_flow(
    client: TestClient,
    *,
    email: str,
    password: str,
    slug: str,
) -> str:
    verifier, challenge = _pkce_pair()
    redirect_uri = "https://claude.ai/api/mcp/auth_callback"
    reg = client.post(
        "/register",
        json={
            "client_name": "Claude E2E",
            "redirect_uris": [redirect_uri],
            "grant_types": ["authorization_code", "refresh_token"],
            "response_types": ["code"],
            "token_endpoint_auth_method": "none",
        },
    )
    assert reg.status_code == 201
    client_id = reg.json()["client_id"]
    auth_r = client.get(
        "/authorize",
        params={
            "client_id": client_id,
            "redirect_uri": redirect_uri,
            "response_type": "code",
            "code_challenge": challenge,
            "code_challenge_method": "S256",
            "state": "e2e",
        },
    )
    req_id = parse_qs(urlparse(auth_r.headers["location"]).query)["request_id"][0]
    consent = client.post(
        "/oauth/consent",
        data={
            "request_id": req_id,
            "email": email,
            "password": password,
            "workspace_slug": slug,
        },
    )
    code = parse_qs(urlparse(consent.headers["location"]).query)["code"][0]
    tok_form = {
        "grant_type": "authorization_code",
        "client_id": client_id,
        "code": code,
        "redirect_uri": redirect_uri,
        "code_verifier": verifier,
    }
    tok = client.post("/token", data=tok_form)
    assert tok.status_code == 200
    return str(tok.json()["access_token"])


def test_remote_mcp_oauth_pkce_to_audit_url_as_editor(
    db_conn: psycopg.Connection[Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Offline E2E: RFC 9728 -> DCR -> PKCE consent as editor -> macy_audit_url."""
    slug = f"ws-e2e-ai-{uuid.uuid4().hex[:8]}"
    ws_id = services.create_workspace(db_conn, slug=slug, name="E2E AI WS")["workspace_id"]
    admin_id = services.add_workspace_owner(
        db_conn, workspace_slug=slug, email=f"admin-{uuid.uuid4().hex[:6]}@example.com"
    )["user"]["user_id"]
    editor_email = f"editor-{uuid.uuid4().hex[:6]}@example.com"
    editor_id = db.create_or_get_user(conn=db_conn, email=editor_email, name="Marketer")["user_id"]
    db.create_membership(db_conn, workspace_id=ws_id, user_id=editor_id, role="editor")
    password = "MarketerPass!2026"  # noqa: S105
    db.set_user_password_hash(
        db_conn, user_id=editor_id, password_hash=auth.hash_password(password)
    )
    services.set_enabled_capabilities(
        db_conn,
        workspace_id=ws_id,
        user_id=admin_id,
        enabled_capabilities=["core-compliance", "seo-audit", "team-collab", "remote-mcp"],
    )
    db_conn.commit()

    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.setenv("MCP_PUBLIC_URL", "http://127.0.0.1:8765")
    monkeypatch.delenv("MCP_AUTH_TOKEN", raising=False)

    app = create_mcp_server(transport="streamable-http").create_http_app(host="127.0.0.1")
    with TestClient(app, base_url="http://127.0.0.1:8765", follow_redirects=False) as client:
        unauth = client.post("/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "ping"})
        assert unauth.status_code == 401
        assert "/.well-known/oauth-protected-resource" in unauth.headers["www-authenticate"]
        assert client.get("/.well-known/oauth-protected-resource").status_code == 200

        access_tok = _complete_pkce_flow(client, email=editor_email, password=password, slug=slug)
        headers = {
            "Authorization": f"Bearer {access_tok}",
            "Accept": "application/json, text/event-stream",
            "Content-Type": "application/json",
        }
        init_payload = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {
                "protocolVersion": "2025-03-26",
                "capabilities": {},
                "clientInfo": {"name": "claude-e2e", "version": "1.0"},
            },
        }
        init_r = client.post("/mcp", headers=headers, json=init_payload)
        headers["mcp-session-id"] = init_r.headers["mcp-session-id"]
        client.post(
            "/mcp",
            headers=headers,
            json={"jsonrpc": "2.0", "method": "notifications/initialized"},
        )
        fake_html = (
            "<html><head><title>Acme Marketing Guide</title>"
            "<meta name='description' content='SEO and GEO guide for teams.'></head>"
            "<body><h1>Marketing Guide</h1><p>Content intelligence.</p></body></html>"
        )
        fake_resp = type(
            "_Resp",
            (),
            {
                "status_code": 200,
                "text": fake_html,
                "content": fake_html.encode("utf-8"),
                "headers": {"content-type": "text/html"},
                "url": "https://example.com/guide",
            },
        )()
        with patch("engine.safe_http.safe_request", return_value=fake_resp):
            audit_r = client.post(
                "/mcp",
                headers=headers,
                json={
                    "jsonrpc": "2.0",
                    "id": 2,
                    "method": "tools/call",
                    "params": {
                        "name": "macy_audit_url",
                        "arguments": {
                            "workspace_id": str(ws_id),
                            "url": "https://example.com/guide",
                        },
                    },
                },
            )
        assert audit_r.status_code == 200
        assert _extract_mcp_result(audit_r)["result"]["structuredContent"]["ok"] is True
