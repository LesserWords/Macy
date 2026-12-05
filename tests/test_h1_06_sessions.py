"""H1-06: revocable server-side sessions, Secure cookies, non-blocking verify (ADR-040, #38)."""

from __future__ import annotations

import ast
import asyncio
import base64
import hashlib
import hmac
import inspect
import json
import time
import uuid
from typing import Any

import psycopg
import pytest
from mcp.server.auth.provider import AccessToken
from starlette.applications import Starlette
from starlette.testclient import TestClient

from engine import services
from engine.api.app import create_api_app
from engine.mcp import oauth
from engine.mcp.server import BearerAuthASGIMiddleware

PW = f"session-{uuid.uuid4().hex}"
ENC_KEY = f"enc-{uuid.uuid4().hex}"


@pytest.fixture
def user(db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.delenv("MACY_SESSION_SECRET", raising=False)
    monkeypatch.delenv("APP_ENCRYPTION_KEY", raising=False)
    slug = f"ws-h1-06-{uuid.uuid4().hex[:8]}"
    services.create_workspace(db_conn, slug=slug, name="H1-06")
    email = f"h1-06-{uuid.uuid4().hex[:6]}@example.com"
    user_id = services.add_workspace_owner(db_conn, workspace_slug=slug, email=email)["user"][
        "user_id"
    ]
    services.set_local_password(db_conn, user_id=user_id, password=PW)
    db_conn.commit()
    return {"user_id": user_id, "email": email}


def _studio(base_url: str = "http://testserver") -> TestClient:
    return TestClient(create_api_app(env={"APP_ENV": "development"}), base_url=base_url)


def _login(client: TestClient, user: dict[str, Any]) -> Any:
    resp = client.post("/api/v1/auth/login", json={"email": user["email"], "password": PW})
    assert resp.status_code == 200
    return resp


@pytest.mark.parametrize(("env", "secure"), [("production", True), ("development", False)])
def test_session_cookies_are_secure_outside_local(
    user: dict[str, Any], monkeypatch: pytest.MonkeyPatch, env: str, secure: bool
) -> None:
    """Cookie flags: session and CSRF cookies carry `Secure` outside local environments."""
    monkeypatch.setenv("APP_ENV", env)
    with _studio() as client:
        cookies = _login(client, user).headers.get_list("set-cookie")
    assert len(cookies) == 2
    assert all(("; secure" in c.lower()) is secure for c in cookies)


def test_app_encryption_key_cannot_forge_a_session(
    user: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Key separation: a cookie signed with APP_ENCRYPTION_KEY never authenticates."""
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("APP_ENCRYPTION_KEY", ENC_KEY)
    payload = {"user_id": str(user["user_id"]), "email": user["email"], "exp": time.time() + 99}
    raw = json.dumps(payload, separators=(",", ":")).encode()
    b64 = base64.urlsafe_b64encode(raw).rstrip(b"=").decode()
    sig = hmac.new(ENC_KEY.encode(), b64.encode(), hashlib.sha256).hexdigest()
    with _studio("https://testserver") as client:  # Secure cookies need HTTPS
        client.cookies.set("macy_session", f"{b64}.{sig}")
        assert client.get("/api/v1/auth/me").status_code == 401
        client.cookies.clear()
        _login(client, user)  # production sign-in needs no signing secret
        assert client.get("/api/v1/auth/me").status_code == 200


def test_logout_ends_the_session(user: dict[str, Any]) -> None:
    """Revocation: a session cookie stops working after sign-out."""
    with _studio() as client:
        login = _login(client, user)
        old = login.cookies["macy_session"]
        out = client.post(
            "/api/v1/auth/logout", headers={"X-CSRF-Token": login.cookies["macy_csrf"]}
        )
        assert out.status_code == 200
        client.cookies.set("macy_session", old)
        assert client.get("/api/v1/auth/me").status_code == 401


def test_password_change_ends_existing_sessions(user: dict[str, Any]) -> None:
    """Revocation: setting a new password ends every session of that user."""
    with _studio() as client:
        _login(client, user)
        assert client.get("/api/v1/auth/me").status_code == 200
        services.set_local_password(user_id=user["user_id"], password=f"new-{PW}")
        assert client.get("/api/v1/auth/me").status_code == 401


def _thread_probe(seen: list[str]) -> Any:
    def probe(*_args: Any, **_kwargs: Any) -> None:
        try:
            asyncio.get_running_loop()
        except RuntimeError:
            seen.append("thread")
        else:
            seen.append("event-loop")

    return probe


def test_mcp_bearer_verification_runs_off_the_event_loop() -> None:
    """Non-blocking verify: PAT and OAuth token checks (DB calls) run in a worker thread."""
    seen: list[str] = []
    probe = _thread_probe(seen)
    app = BearerAuthASGIMiddleware(
        Starlette(), expected_token="", token_verifier=probe, oauth_verifier=probe
    )
    with TestClient(app) as client:
        resp = client.post("/mcp", headers={"Authorization": "Bearer macy_pat_x"})
    assert resp.status_code == 401
    assert seen == ["thread", "thread"]


def test_oauth_provider_calls_services_off_the_event_loop(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Non-blocking verify: provider methods hand every services call to a worker thread."""
    seen: list[str] = []
    monkeypatch.setattr(services, "get_oauth_client", _thread_probe(seen))
    assert asyncio.run(oauth.MacyOAuthProvider().get_client("c")) is None
    assert seen == ["thread"]

    direct = [
        f"{fn.name}: services.{call.func.attr}"
        for fn in ast.walk(ast.parse(inspect.getsource(oauth.MacyOAuthProvider)))
        if isinstance(fn, ast.AsyncFunctionDef)
        for call in ast.walk(fn)
        if isinstance(call, ast.Call)
        and isinstance(call.func, ast.Attribute)
        and isinstance(call.func.value, ast.Name)
        and call.func.value.id == "services"
    ]
    assert direct == []


def test_oauth_provider_revoke_runs_off_the_event_loop(monkeypatch: pytest.MonkeyPatch) -> None:
    """Non-blocking verify: token revocation also runs in a worker thread."""
    seen: list[str] = []
    monkeypatch.setattr(services, "revoke_oauth_token", _thread_probe(seen))
    token = AccessToken(token="macy_oauth_x", client_id="c", scopes=[])  # noqa: S106
    asyncio.run(oauth.MacyOAuthProvider().revoke_token(token))
    assert seen == ["thread"]
