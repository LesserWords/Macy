"""H1-05: OAuth consent uses the Studio session and shows client identity (ADR-040, #38)."""

from __future__ import annotations

import base64
import hashlib
import secrets
import uuid
from typing import Any
from urllib.parse import parse_qs, urlparse

import psycopg
import pytest
from starlette.testclient import TestClient

from engine import services
from engine.api.deps import CSRF_COOKIE_NAME, SESSION_COOKIE_NAME, sign_session_token
from tests.oauth_stack import caddy_stack

REDIRECT_URI = "https://claude.ai/api/mcp/auth_callback"
CLIENT_NAME = "Claude Custom Connector"


@pytest.fixture
def bed(db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    """Workspace with remote-mcp on and a Google-only owner (no password hash)."""
    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.setenv("MCP_PUBLIC_URL", "http://127.0.0.1:8765")
    monkeypatch.delenv("MCP_AUTH_TOKEN", raising=False)
    slug = f"ws-h1-05-{uuid.uuid4().hex[:8]}"
    ws = services.create_workspace(db_conn, slug=slug, name="H1-05")
    email = f"google-only-{uuid.uuid4().hex[:6]}@example.com"
    user_id = services.add_workspace_owner(db_conn, workspace_slug=slug, email=email)["user"][
        "user_id"
    ]
    services.set_enabled_capabilities(
        db_conn,
        workspace_id=ws["workspace_id"],
        user_id=user_id,
        enabled_capabilities=["core-compliance", "remote-mcp"],
    )
    db_conn.commit()
    return {"slug": slug, "user_id": user_id, "email": email}


def _pkce() -> tuple[str, str]:
    verifier = secrets.token_urlsafe(48)
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    return verifier, base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")


def _authorize(client: TestClient, challenge: str) -> tuple[str, str]:
    reg = client.post(
        "/oauth/register",
        json={
            "client_name": CLIENT_NAME,
            "redirect_uris": [REDIRECT_URI],
            "grant_types": ["authorization_code", "refresh_token"],
            "response_types": ["code"],
            "token_endpoint_auth_method": "none",
        },
    )
    client_id = reg.json()["client_id"]
    auth = client.get(
        "/oauth/authorize",
        params={
            "client_id": client_id,
            "redirect_uri": REDIRECT_URI,
            "response_type": "code",
            "code_challenge": challenge,
            "code_challenge_method": "S256",
            "state": "st",
        },
    )
    return client_id, parse_qs(urlparse(auth.headers["location"]).query)["request_id"][0]


def _sign_in(client: TestClient, bed: dict[str, Any]) -> str:
    client.cookies.set(
        SESSION_COOKIE_NAME, sign_session_token(user_id=bed["user_id"], email=bed["email"])
    )
    csrf = secrets.token_urlsafe(16)
    client.cookies.set(CSRF_COOKIE_NAME, csrf)
    return csrf


def _client() -> TestClient:
    return TestClient(caddy_stack(), base_url="http://127.0.0.1:8765", follow_redirects=False)


def test_consent_shows_client_name_and_redirect_host(bed: dict[str, Any]) -> None:
    """Client transparency: the signed-in user sees who asks and where the code goes."""
    with _client() as client:
        _, request_id = _authorize(client, _pkce()[1])
        _sign_in(client, bed)
        page = client.get("/oauth/consent", params={"request_id": request_id})
    assert page.status_code == 200
    assert CLIENT_NAME in page.text
    assert "claude.ai" in page.text
    assert "type='password'" not in page.text and 'type="password"' not in page.text
    assert page.headers["x-frame-options"] == "DENY"
    assert "frame-ancestors 'none'" in page.headers["content-security-policy"]


def test_consent_page_issues_a_csrf_cookie_when_missing(bed: dict[str, Any]) -> None:
    """A signed-in user without a CSRF cookie gets one, and the form carries the same value."""
    with _client() as client:
        _, request_id = _authorize(client, _pkce()[1])
        _sign_in(client, bed)
        client.cookies.delete(CSRF_COOKIE_NAME)
        page = client.get("/oauth/consent", params={"request_id": request_id})
    csrf = page.cookies[CSRF_COOKIE_NAME]
    assert f"name='csrf_token' value='{csrf}'" in page.text


def test_consent_without_session_sends_user_to_sign_in(bed: dict[str, Any]) -> None:
    """No session: GET redirects to Studio sign-in; POST issues no code."""
    with _client() as client:
        _, request_id = _authorize(client, _pkce()[1])
        page = client.get("/oauth/consent", params={"request_id": request_id})
        post = client.post(
            "/oauth/consent", data={"request_id": request_id, "workspace_slug": bed["slug"]}
        )
    assert page.status_code == 302
    target = urlparse(page.headers["location"])
    assert target.path == "/studio/"
    assert parse_qs(target.query)["next"] == [f"/oauth/consent?request_id={request_id}"]
    assert post.status_code == 401
    assert "code=" not in post.headers.get("location", "")


def test_consent_post_needs_matching_csrf_token(bed: dict[str, Any]) -> None:
    """Cross-site form post with the session cookie but no CSRF token is refused."""
    with _client() as client:
        _, request_id = _authorize(client, _pkce()[1])
        _sign_in(client, bed)
        post = client.post(
            "/oauth/consent",
            data={"request_id": request_id, "workspace_slug": bed["slug"], "csrf_token": "x"},
        )
    assert post.status_code == 403


@pytest.mark.parametrize("case", ["unknown-request", "not-a-member"])
def test_consent_errors_are_plain_400(bed: dict[str, Any], case: str) -> None:
    """Plain errors: a bad request or workspace returns 400 with a message, never 500."""
    with _client() as client:
        _, request_id = _authorize(client, _pkce()[1])
        csrf = _sign_in(client, bed)
        data = {"request_id": request_id, "workspace_slug": bed["slug"], "csrf_token": csrf}
        if case == "unknown-request":
            data["request_id"] = "req_unknown"
        else:
            data["workspace_slug"] = f"other-{uuid.uuid4().hex[:6]}"
        post = client.post("/oauth/consent", data=data)
    assert post.status_code == 400
    assert post.headers["content-type"].startswith("text/html")
    assert ("expired" if case == "unknown-request" else "not found") in post.text


def test_consent_request_lookup_on_caller_connection(db_conn: psycopg.Connection[Any]) -> None:
    """Service path with the caller's connection: unknown request gives None."""
    assert services.get_oauth_consent_request(db_conn, pending_request_id="req_unknown") is None


def test_google_only_user_approves_with_studio_session(bed: dict[str, Any]) -> None:
    """A user without a password approves consent through the ADR-040 session."""
    with _client() as client:
        _, request_id = _authorize(client, _pkce()[1])
        csrf = _sign_in(client, bed)
        post = client.post(
            "/oauth/consent",
            data={"request_id": request_id, "workspace_slug": bed["slug"], "csrf_token": csrf},
        )
    assert post.status_code == 302
    location = urlparse(post.headers["location"])
    assert location.netloc == "claude.ai"
    assert parse_qs(location.query)["code"][0].startswith("macy_code_")


def test_refresh_token_replay_revokes_the_grant(bed: dict[str, Any]) -> None:
    """Replaying a rotated refresh token revokes every token of that grant."""
    verifier, challenge = _pkce()
    with _client() as client:
        client_id, request_id = _authorize(client, challenge)
        csrf = _sign_in(client, bed)
        post = client.post(
            "/oauth/consent",
            data={"request_id": request_id, "workspace_slug": bed["slug"], "csrf_token": csrf},
        )
        code = parse_qs(urlparse(post.headers["location"]).query)["code"][0]
        first = client.post(
            "/oauth/token",
            data={
                "grant_type": "authorization_code",
                "client_id": client_id,
                "code": code,
                "redirect_uri": REDIRECT_URI,
                "code_verifier": verifier,
            },
        ).json()

        def _refresh(token: str) -> Any:
            return client.post(
                "/oauth/token",
                data={
                    "grant_type": "refresh_token",
                    "client_id": client_id,
                    "refresh_token": token,
                },
            )

        second = _refresh(first["refresh_token"])
        assert second.status_code == 200
        assert _refresh(first["refresh_token"]).status_code == 400
        assert _refresh(second.json()["refresh_token"]).status_code == 400
    assert services.verify_oauth_access_token(raw_token=second.json()["access_token"]) is None
