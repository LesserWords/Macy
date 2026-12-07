"""M16-01 Red->Green tests: Studio workspace switcher roles and personal token list (#28)."""

from __future__ import annotations

import uuid
from typing import Any

import psycopg
import pytest
from starlette.testclient import TestClient

from engine import db, passwords, services

PASSWORD = "SwitchPass!2026"  # noqa: S105


def _owner_workspace(
    conn: psycopg.Connection[Any], caps: list[str], email: str | None = None
) -> dict[str, Any]:
    slug = f"ws-m16-sw-{uuid.uuid4().hex[:8]}"
    ws_id = services.create_workspace(conn, slug=slug, name=f"Switch {slug}")["workspace_id"]
    email = email or f"owner-{uuid.uuid4().hex[:6]}@example.com"
    user_id = services.add_workspace_owner(conn, workspace_slug=slug, email=email)["user"][
        "user_id"
    ]
    services.set_enabled_capabilities(
        conn, workspace_id=ws_id, user_id=user_id, enabled_capabilities=caps
    )
    db.set_user_password_hash(
        conn, user_id=user_id, password_hash=passwords.hash_password(PASSWORD)
    )
    conn.commit()
    return {"workspace_id": ws_id, "user_id": user_id, "email": email}


def _login(client: TestClient, email: str) -> dict[str, Any]:
    resp = client.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD})
    assert resp.status_code == 200
    return dict(resp.json())


def test_me_lists_every_workspace_with_normalized_roles(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    from engine.api.app import create_api_app

    own = _owner_workspace(db_conn, ["core-compliance"])
    other = _owner_workspace(db_conn, ["core-compliance"])
    db.create_membership(
        db_conn, workspace_id=other["workspace_id"], user_id=own["user_id"], role="editor"
    )
    db_conn.commit()
    monkeypatch.setenv("APP_ENV", "development")
    expected = {str(own["workspace_id"]): "admin", str(other["workspace_id"]): "editor"}
    with TestClient(create_api_app()) as client:
        login = _login(client, own["email"])
        me = client.get("/api/v1/auth/me").json()
        for body in (login, me):
            roles = {str(w["workspace_id"]): w["role"] for w in body["workspaces"]}
            assert roles == expected


def test_studio_lists_and_revokes_personal_tokens(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    from engine.api.app import create_api_app

    ws = _owner_workspace(db_conn, ["core-compliance", "remote-mcp"])
    monkeypatch.setenv("APP_ENV", "development")
    with TestClient(create_api_app()) as client:
        login = client.post("/api/v1/auth/login", json={"email": ws["email"], "password": PASSWORD})
        hdrs = {"X-CSRF-Token": login.cookies["macy_csrf"]}
        query = f"workspace_id={ws['workspace_id']}"
        created = client.post(
            "/api/v1/mcp/tokens",
            json={"workspace_id": str(ws["workspace_id"]), "name": "Cursor"},
            headers=hdrs,
        ).json()["token"]
        raw = str(created["token"])
        assert services.verify_user_mcp_token(raw_token=raw) is not None

        items = client.get(f"/api/v1/mcp/tokens?{query}").json()["items"]
        assert [(i["name"], i["revoked_at"]) for i in items] == [("Cursor", None)]
        assert all("token_hash" not in i and "token" not in i for i in items)

        gone = client.delete(f"/api/v1/mcp/tokens/{items[0]['id']}?{query}", headers=hdrs)
        assert gone.status_code == 200
        assert client.get(f"/api/v1/mcp/tokens?{query}").json()["items"][0]["revoked_at"]
    assert services.verify_user_mcp_token(raw_token=raw) is None
