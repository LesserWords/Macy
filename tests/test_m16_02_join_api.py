"""M16-02 Red->Green tests: Studio join page redeems invites with H1-01 rules (#28)."""

from __future__ import annotations

import uuid
from typing import Any
from urllib.parse import parse_qs, urlparse

import psycopg
import pytest

from engine import db, passwords, services
from tests import test_m15_05_google_sign_in as google
from tests import test_m16_01_admin_api as admin_api

team = admin_api.team
NEW_PASSWORD = "JoinPass!2026"  # noqa: S105


def _invite(team: dict[str, Any], email: str, role: str = "editor") -> str:
    return str(
        services.create_workspace_invite(
            workspace_id=team["workspace_id"], actor_user_id=team["admin"], email=email, role=role
        )["token"]
    )


def _roles(client: Any) -> dict[str, str]:
    me = client.get("/api/v1/auth/me").json()
    return {str(w["workspace_id"]): w["role"] for w in me["workspaces"]}


def test_join_creates_account_with_password_and_signs_in(
    team: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    email = f"new-{uuid.uuid4().hex[:6]}@example.com"
    token = _invite(team, email)
    with admin_api._client(monkeypatch) as client:
        info = client.post("/api/v1/auth/invite", json={"token": token})
        assert info.status_code == 200, info.text
        assert (info.json()["email"], info.json()["role"]) == (email, "editor")
        assert info.json()["workspace_name"] == "M16 admin"

        no_password = client.post("/api/v1/auth/invite/accept", json={"token": token})
        assert no_password.status_code == 400
        assert client.post("/api/v1/auth/invite", json={"token": token}).status_code == 200

        joined = client.post(
            "/api/v1/auth/invite/accept", json={"token": token, "password": NEW_PASSWORD}
        )
        assert joined.status_code == 200, joined.text
        assert _roles(client) == {str(team["workspace_id"]): "editor"}
        client.cookies.clear()
        again = client.post(
            "/api/v1/auth/invite/accept", json={"token": token, "password": NEW_PASSWORD}
        )
        assert again.status_code == 400


def test_join_existing_account_must_authenticate(
    team: dict[str, Any], db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    slug = f"ws-m16-join-{uuid.uuid4().hex[:8]}"
    services.create_workspace(db_conn, slug=slug, name="Other")
    email = f"existing-{uuid.uuid4().hex[:6]}@example.com"
    user_id = services.add_workspace_owner(db_conn, workspace_slug=slug, email=email)["user"][
        "user_id"
    ]
    db.set_user_password_hash(
        db_conn, user_id=user_id, password_hash=passwords.hash_password(admin_api.PASSWORD)
    )
    db_conn.commit()
    token = _invite(team, email, role="viewer")
    ws = str(team["workspace_id"])
    with admin_api._client(monkeypatch) as client:
        stranger = admin_api._login(client, team["editor_email"])
        as_other = client.post(
            "/api/v1/auth/invite/accept", json={"token": token}, headers=stranger
        )
        assert as_other.status_code == 403
        client.cookies.clear()

        wrong = client.post(
            "/api/v1/auth/invite/accept", json={"token": token, "password": "not-it"}
        )
        assert wrong.status_code == 403
        assert (
            db.get_membership(db_conn, workspace_id=team["workspace_id"], user_id=user_id) is None
        )

        hdrs = admin_api._login(client, email)
        joined = client.post("/api/v1/auth/invite/accept", json={"token": token}, headers=hdrs)
        assert joined.status_code == 200, joined.text
        assert _roles(client)[ws] == "viewer"


def test_join_with_google_for_invited_email(
    team: dict[str, Any], db_conn: psycopg.Connection[Any]
) -> None:
    email = f"g-{uuid.uuid4().hex[:6]}@example.com"
    token = _invite(team, email)
    flow: dict[str, str] = {}

    def claims(challenge: str) -> dict[str, Any]:
        return google._claims(email, flow["nonce"])

    with google._client(google.GOOGLE_ENV, google._fake_google(claims, google.GOOGLE_KEY)) as c:
        start = c.get("/api/v1/auth/google/start", params={"invite": token}, follow_redirects=False)
        assert start.status_code == 302
        flow |= {k: v[0] for k, v in parse_qs(urlparse(start.headers["location"]).query).items()}
        done = c.get(
            "/api/v1/auth/google/callback",
            params={"code": "code-1", "state": flow["state"]},
            follow_redirects=False,
        )
        assert done.status_code == 302
        assert done.headers["location"] == "/"
        assert _roles(c) == {str(team["workspace_id"]): "editor"}
    assert services.get_user_by_email(email=email) is not None
