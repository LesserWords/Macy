"""M15-05 Red->Green tests: Google OpenID Connect sign-in in the Studio API (ADR-040, A1)."""

from __future__ import annotations

import base64
import hashlib
import time
import uuid
from collections.abc import Callable
from typing import Any
from urllib.parse import parse_qs, urlparse

import httpx
import psycopg
import pytest
from joserfc import jwt
from joserfc.jwk import KeySet, RSAKey
from starlette.testclient import TestClient

from engine import services

CLIENT_ID = "macy-test.apps.googleusercontent.com"
ORIGIN = "https://studio.example.com"
GOOGLE_ENV = {
    "GOOGLE_CLIENT_ID": CLIENT_ID,
    "GOOGLE_CLIENT_SECRET": "test-secret",  # noqa: S105
    "DOMAIN": "studio.example.com",
    "APP_ENV": "development",
}
METADATA = {
    "issuer": "https://accounts.google.com",
    "authorization_endpoint": "https://accounts.google.com/o/oauth2/v2/auth",
    "token_endpoint": "https://oauth2.googleapis.com/token",
    "jwks_uri": "https://www.googleapis.com/oauth2/v3/certs",
}
GOOGLE_KEY = RSAKey.generate_key(auto_kid=True)
OTHER_KEY = RSAKey.generate_key(auto_kid=True)


def _seed_user(conn: psycopg.Connection[Any]) -> str:
    slug = f"ws-google-{uuid.uuid4().hex[:8]}"
    services.create_workspace(conn, slug=slug, name="Google sign-in")
    email = f"google-{uuid.uuid4().hex[:6]}@example.com"
    services.add_workspace_owner(conn, workspace_slug=slug, email=email)
    conn.commit()
    return email


def _fake_google(token_claims: Callable[[str], dict[str, Any]], key: RSAKey) -> httpx.Client:
    """Serve discovery, JWKS, and a token endpoint that checks the PKCE verifier."""
    seen: dict[str, str] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("openid-configuration"):
            return httpx.Response(200, json=METADATA)
        if str(request.url) == METADATA["jwks_uri"]:
            return httpx.Response(200, json=KeySet([GOOGLE_KEY]).as_dict(private=False))
        form = parse_qs(request.content.decode())
        verifier = form["code_verifier"][0]
        digest = hashlib.sha256(verifier.encode()).digest()
        seen["challenge"] = base64.urlsafe_b64encode(digest).rstrip(b"=").decode()
        assert form["client_secret"] == ["test-secret"]
        assert form["code"] == ["code-1"]
        claims = token_claims(seen["challenge"])
        id_token = jwt.encode({"alg": "RS256", "kid": key.kid}, claims, key)
        return httpx.Response(200, json={"id_token": id_token, "token_type": "Bearer"})

    return httpx.Client(transport=httpx.MockTransport(handler))


def _client(env: dict[str, str], http: httpx.Client | None = None) -> TestClient:
    from engine.api.google_oidc import http_client  # type: ignore[import-untyped]

    from engine.api.app import create_api_app

    app = create_api_app(env=env)
    if http is not None:
        app.dependency_overrides[http_client] = lambda: http
    return TestClient(app, base_url=ORIGIN)


def _start(client: TestClient, next_url: str | None = None) -> dict[str, str]:
    params = {"next": next_url} if next_url else {}
    resp = client.get("/api/v1/auth/google/start", params=params, follow_redirects=False)
    assert resp.status_code == 302
    loc = urlparse(resp.headers["location"])
    assert f"{loc.scheme}://{loc.netloc}{loc.path}" == METADATA["authorization_endpoint"]
    query = {k: v[0] for k, v in parse_qs(loc.query).items()}
    assert query["client_id"] == CLIENT_ID
    assert query["redirect_uri"] == f"{ORIGIN}/api/v1/auth/google/callback"
    assert query["response_type"] == "code"
    assert query["code_challenge_method"] == "S256"
    assert "openid" in query["scope"].split() and "email" in query["scope"].split()
    return query


def _claims(email: str, nonce: str, **over: Any) -> dict[str, Any]:
    now = int(time.time())
    return {
        "iss": METADATA["issuer"],
        "aud": CLIENT_ID,
        "sub": "google-sub-1",
        "email": email,
        "email_verified": True,
        "nonce": nonce,
        "iat": now,
        "exp": now + 300,
    } | over


def test_google_sign_in_opens_session(db_conn: psycopg.Connection[Any]) -> None:
    email = _seed_user(db_conn)
    flow: dict[str, str] = {}

    def claims(challenge: str) -> dict[str, Any]:
        assert challenge == flow["code_challenge"]
        return _claims(email.upper(), flow["nonce"])

    with _client(GOOGLE_ENV, _fake_google(claims, GOOGLE_KEY)) as client:
        assert client.get("/api/v1/auth/providers").json() == {"password": True, "google": True}
        flow |= _start(client, "/oauth/consent?request_id=req-1")
        done = client.get(
            "/api/v1/auth/google/callback",
            params={"code": "code-1", "state": flow["state"]},
            follow_redirects=False,
        )
        assert done.status_code == 302
        assert done.headers["location"] == "/oauth/consent?request_id=req-1"
        set_cookie = done.headers.get_list("set-cookie")
        assert any(c.startswith("macy_session=") and "HttpOnly" in c for c in set_cookie)
        assert client.get("/api/v1/auth/me").json()["user"]["email"] == email

        # An unsafe `next` never leaves Studio.
        flow |= _start(client, "https://evil.example/steal")
        done = client.get(
            "/api/v1/auth/google/callback",
            params={"code": "code-1", "state": flow["state"]},
            follow_redirects=False,
        )
        assert done.headers["location"] == "/studio/"


@pytest.mark.parametrize(
    ("case", "error"),
    [
        ("state", "google_failed"),
        ("denied", "google_failed"),
        ("no_flow", "google_failed"),
        ("nonce", "google_failed"),
        ("aud", "google_failed"),
        ("iss", "google_failed"),
        ("expired", "google_failed"),
        ("signature", "google_failed"),
        ("unverified", "google_failed"),
        ("unknown", "google_no_account"),
    ],
)
def test_google_sign_in_refuses_bad_flow(
    db_conn: psycopg.Connection[Any], case: str, error: str
) -> None:
    email = _seed_user(db_conn)
    flow: dict[str, str] = {}
    overrides: dict[str, dict[str, Any]] = {
        "nonce": {"nonce": "other-nonce"},
        "aud": {"aud": "someone-else.apps.googleusercontent.com"},
        "iss": {"iss": "https://evil.example"},
        "expired": {"exp": int(time.time()) - 600},
        "unverified": {"email_verified": False},
        "unknown": {"email": "nobody-google@example.com"},
    }
    over = overrides.get(case, {})
    key = OTHER_KEY if case == "signature" else GOOGLE_KEY

    def claims(_challenge: str) -> dict[str, Any]:
        return _claims(email, flow["nonce"], **over)

    with _client(GOOGLE_ENV, _fake_google(claims, key)) as client:
        flow |= _start(client)
        params = {"code": "code-1", "state": flow["state"]}
        if case == "state":
            params["state"] = "forged-state"
        if case == "denied":
            params = {"error": "access_denied", "state": flow["state"]}
        if case == "no_flow":
            client.cookies.clear()
        done = client.get("/api/v1/auth/google/callback", params=params, follow_redirects=False)
        assert done.status_code == 302
        assert done.headers["location"] == f"/studio/?login_error={error}"
        assert not any(c.startswith("macy_session=") for c in done.headers.get_list("set-cookie"))
        assert client.get("/api/v1/auth/me").status_code == 401


@pytest.mark.parametrize(
    "env",
    [
        {"APP_ENV": "development"},
        {k: v for k, v in GOOGLE_ENV.items() if k != "DOMAIN"},
        {k: v for k, v in GOOGLE_ENV.items() if k != "GOOGLE_CLIENT_SECRET"},
    ],
)
def test_google_provider_off_without_config(env: dict[str, str]) -> None:
    with _client(env) as client:
        assert client.get("/api/v1/auth/providers").json() == {"password": True, "google": False}
        assert client.get("/api/v1/auth/google/start", follow_redirects=False).status_code == 404
        callback = client.get("/api/v1/auth/google/callback", follow_redirects=False)
        assert callback.status_code == 404
