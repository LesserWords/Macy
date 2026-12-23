"""M16-01 Red->Green tests: admin settings API, switchboard, and team (ADR-037, ADR-042, #28)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import psycopg
import pytest
from starlette.testclient import TestClient

from engine import db, passwords, services

PASSWORD = "AdminPass!2026"  # noqa: S105
TEAM_CAPS = ["core-compliance", "editorial-pipeline", "team-collab"]


def _admin_routes(ws_id: str, target: str) -> dict[tuple[str, str], tuple[str, dict[str, Any]]]:
    """(method, route path) -> (concrete URL, JSON body) for every /api/v1/admin route."""
    q = f"?workspace_id={ws_id}"
    return {
        ("PUT", "/api/v1/admin/capabilities"): (
            "/api/v1/admin/capabilities",
            {"workspace_id": ws_id, "enabled_capabilities": ["core-compliance"]},
        ),
        ("GET", "/api/v1/admin/invites"): (f"/api/v1/admin/invites{q}", {}),
        ("POST", "/api/v1/admin/invites"): (
            "/api/v1/admin/invites",
            {"workspace_id": ws_id, "email": "new@example.com", "role": "editor"},
        ),
        ("DELETE", "/api/v1/admin/invites/{invite_id}"): (
            f"/api/v1/admin/invites/{uuid.uuid4()}{q}",
            {},
        ),
        ("PUT", "/api/v1/admin/members/{member_id}/role"): (
            f"/api/v1/admin/members/{target}/role",
            {"workspace_id": ws_id, "role": "admin"},
        ),
        ("DELETE", "/api/v1/admin/members/{member_id}"): (
            f"/api/v1/admin/members/{target}{q}",
            {},
        ),
        ("PUT", "/api/v1/admin/campaign"): (
            "/api/v1/admin/campaign",
            {
                "workspace_id": ws_id,
                "locale": "en-US",
                "market": "US",
                "articles_per_week": 1,
                "schedule_cron": "0 9 * * 1",
                "monthly_cap_usd": 1,
                "run_cap_usd": 1,
            },
        ),
        ("PUT", "/api/v1/admin/workspace-color"): (
            "/api/v1/admin/workspace-color",
            {"workspace_id": ws_id, "color": "#0f766e"},
        ),
        ("PUT", "/api/v1/admin/brand"): (
            "/api/v1/admin/brand",
            {"workspace_id": ws_id, "profile": {"voice": "x", "positioning": "y"}},
        ),
        ("POST", "/api/v1/admin/sources"): (
            "/api/v1/admin/sources",
            {
                "workspace_id": ws_id,
                "name": "News",
                "domain": "news.example.com",
                "url": "https://news.example.com/",
                "fetch_mode": "feed",
                "tier": 1,
                "role": "news",
                "locales": ["en-US"],
            },
        ),
        ("POST", "/api/v1/admin/sources/verify"): (
            "/api/v1/admin/sources/verify",
            {"workspace_id": ws_id},
        ),
        ("PUT", "/api/v1/admin/sources/{source_id}/enabled"): (
            f"/api/v1/admin/sources/{uuid.uuid4()}/enabled",
            {"workspace_id": ws_id, "enabled": False},
        ),
        ("PUT", "/api/v1/admin/integrations/{port}"): (
            "/api/v1/admin/integrations/llm",
            {"workspace_id": ws_id, "plugin": "fake"},
        ),
        ("POST", "/api/v1/admin/integrations/preset"): (
            "/api/v1/admin/integrations/preset",
            {"workspace_id": ws_id, "preset_name": "pocket_free"},
        ),
        ("POST", "/api/v1/admin/integrations/{port}/test"): (
            "/api/v1/admin/integrations/llm/test",
            {"workspace_id": ws_id},
        ),
        ("POST", "/api/v1/admin/integrations/inherit"): (
            "/api/v1/admin/integrations/inherit",
            {"workspace_id": ws_id, "parent_workspace_id": str(uuid.uuid4())},
        ),
        ("POST", "/api/v1/admin/integrations/inherit/clear"): (
            "/api/v1/admin/integrations/inherit/clear",
            {"workspace_id": ws_id},
        ),
        ("POST", "/api/v1/admin/webhooks"): (
            "/api/v1/admin/webhooks",
            {"workspace_id": ws_id, "url": "https://hooks.example.com/", "event_types": ["x"]},
        ),
        ("DELETE", "/api/v1/admin/webhooks/{subscription_id}"): (
            f"/api/v1/admin/webhooks/{uuid.uuid4()}{q}",
            {},
        ),
        ("POST", "/api/v1/admin/webhooks/{subscription_id}/deliveries/{event_id}/resend"): (
            f"/api/v1/admin/webhooks/{uuid.uuid4()}/deliveries/{uuid.uuid4()}/resend",
            {"workspace_id": ws_id},
        ),
        ("POST", "/api/v1/admin/publications/import-sitemap"): (
            "/api/v1/admin/publications/import-sitemap",
            {"workspace_id": ws_id, "url": "https://blog.example.com/sitemap.xml"},
        ),
        ("POST", "/api/v1/admin/brand/yaml"): (
            "/api/v1/admin/brand/yaml",
            {"workspace_id": ws_id, "yaml_text": "voice: x\npositioning: y\n"},
        ),
    }


@pytest.fixture
def team(db_conn: psycopg.Connection[Any]) -> dict[str, Any]:
    slug = f"ws-m16-admin-{uuid.uuid4().hex[:8]}"
    ws_id = services.create_workspace(db_conn, slug=slug, name="M16 admin")["workspace_id"]
    ids: dict[str, Any] = {"workspace_id": ws_id}
    for role in ("admin", "editor", "viewer"):
        email = f"{role}-{uuid.uuid4().hex[:6]}@example.com"
        if role == "admin":
            user_id = services.add_workspace_owner(db_conn, workspace_slug=slug, email=email)[
                "user"
            ]["user_id"]
            services.set_enabled_capabilities(
                db_conn, workspace_id=ws_id, user_id=user_id, enabled_capabilities=TEAM_CAPS
            )
        else:
            user_id = db.create_or_get_user(db_conn, email=email)["user_id"]
            services.set_workspace_member_role(
                db_conn,
                workspace_id=ws_id,
                actor_user_id=ids["admin"],
                target_user_id=user_id,
                role=role,
            )
        hashed = passwords.hash_password(PASSWORD)
        db.set_user_password_hash(db_conn, user_id=user_id, password_hash=hashed)
        ids[role] = user_id
        ids[f"{role}_email"] = email
    db_conn.commit()
    return ids


def _client(monkeypatch: pytest.MonkeyPatch) -> TestClient:
    from engine.api.app import create_api_app

    monkeypatch.setenv("APP_ENV", "development")
    return TestClient(create_api_app())


def _login(client: TestClient, email: str) -> dict[str, str]:
    resp = client.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD})
    return {"X-CSRF-Token": resp.cookies["macy_csrf"]}


@pytest.mark.parametrize("role", ["editor", "viewer"])
def test_admin_routes_refuse_editor_and_viewer(
    team: dict[str, Any], monkeypatch: pytest.MonkeyPatch, role: str
) -> None:
    calls = _admin_routes(str(team["workspace_id"]), str(team["admin"]))
    with _client(monkeypatch) as client:
        paths = client.app.openapi()["paths"]  # type: ignore[attr-defined]
        app_routes = {
            (method.upper(), path)
            for path, ops in paths.items()
            if path.startswith("/api/v1/admin")
            for method in ops
        }
        assert app_routes == set(calls), "every admin route needs a guard case here"
        hdrs = _login(client, team[f"{role}_email"])
        for (method, _), (url, body) in calls.items():
            resp = client.request(method, url, json=body or None, headers=hdrs)
            assert resp.status_code == 403, (method, url, resp.text)
            assert resp.json()["code"] == "PERMISSION_DENIED", (method, url)


def test_capability_switchboard_updates_navigation_live(
    team: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    ws = str(team["workspace_id"])
    with _client(monkeypatch) as client:
        hdrs = _login(client, team["admin_email"])
        for caps in (TEAM_CAPS + ["seo-audit"], ["core-compliance"]):
            resp = client.put(
                "/api/v1/admin/capabilities",
                json={"workspace_id": ws, "enabled_capabilities": caps},
                headers=hdrs,
            )
            assert resp.status_code == 200
            home = client.get(f"/api/v1/home?workspace_id={ws}").json()
            assert sorted(home["enabled_capabilities"]) == sorted(caps)
        bad = client.put(
            "/api/v1/admin/capabilities",
            json={"workspace_id": ws, "enabled_capabilities": ["no-such-capability"]},
            headers=hdrs,
        )
        assert bad.status_code == 400


def test_admin_manages_team_and_invites(
    team: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    ws = str(team["workspace_id"])
    q = f"?workspace_id={ws}"
    with _client(monkeypatch) as client:
        hdrs = _login(client, team["admin_email"])
        created = client.post(
            "/api/v1/admin/invites",
            json={"workspace_id": ws, "email": "Join@Example.com", "role": "viewer"},
            headers=hdrs,
        )
        assert created.status_code == 201
        assert created.json()["invite"]["token"].startswith("macy_inv_")
        invites = client.get(f"/api/v1/admin/invites{q}").json()["items"]
        assert [(i["email"], i["role"]) for i in invites] == [("join@example.com", "viewer")]
        assert all("token_hash" not in i for i in invites)
        revoked = client.delete(f"/api/v1/admin/invites/{invites[0]['id']}{q}", headers=hdrs)
        assert revoked.status_code == 200

        role = client.put(
            f"/api/v1/admin/members/{team['viewer']}/role",
            json={"workspace_id": ws, "role": "editor"},
            headers=hdrs,
        )
        assert role.status_code == 200
        removed = client.delete(f"/api/v1/admin/members/{team['editor']}{q}", headers=hdrs)
        assert removed.status_code == 200

        members = client.get(f"/api/v1/members{q}").json()["items"]
        roles = {m["email"]: m["role"] for m in members}
        assert roles == {team["admin_email"]: "admin", team["viewer_email"]: "editor"}


def test_invite_list_holds_only_open_invites(
    team: dict[str, Any], db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    ws = str(team["workspace_id"])
    q = f"?workspace_id={ws}"
    with _client(monkeypatch) as client:
        hdrs = _login(client, team["admin_email"])

        tag = uuid.uuid4().hex[:8]

        def invite(name: str) -> dict[str, Any]:
            res = client.post(
                "/api/v1/admin/invites",
                json={"workspace_id": ws, "email": f"{name}-{tag}@example.com", "role": "viewer"},
                headers=hdrs,
            )
            assert res.status_code == 201
            return dict(res.json()["invite"])

        opened = invite("open")
        accepted = invite("accepted")
        revoked = invite("revoked")
        expired = invite("expired")

        services.accept_workspace_invite(token=accepted["token"], email=accepted["email"])
        assert (
            client.delete(f"/api/v1/admin/invites/{revoked['id']}{q}", headers=hdrs).status_code
            == 200
        )
        db_conn.execute(
            "UPDATE workspace_invites SET expires_at = %(past)s WHERE id = %(id)s",
            {"past": datetime.now(UTC) - timedelta(hours=1), "id": expired["id"]},
        )
        db_conn.commit()

        items = client.get(f"/api/v1/admin/invites{q}").json()["items"]

    assert [i["email"] for i in items] == [opened["email"]]
