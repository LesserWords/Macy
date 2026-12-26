"""#274 Red tests: per-workspace colour set by an admin, listed in /auth/me (ADR-037, ADR-044)."""

from __future__ import annotations

import threading
import time
import uuid
from typing import Any

import psycopg
import pytest
from starlette.testclient import TestClient

from engine import db, events, passwords, services
from tests.conftest import TEST_DATABASE_URL

PASSWORD = "ColourPass!2026"  # noqa: S105
TEAM_CAPS = ["core-compliance", "editorial-pipeline", "team-collab"]
URL = "/api/v1/admin/workspace-color"


@pytest.fixture
def two(db_conn: psycopg.Connection[Any]) -> dict[str, Any]:
    """Workspace A with admin, editor and viewer; workspace B with its own admin."""
    out: dict[str, Any] = {}
    for key in ("a", "b"):
        slug = f"ws-colour-{key}-{uuid.uuid4().hex[:8]}"
        ws_id = services.create_workspace(db_conn, slug=slug, name=f"Colour {key}")["workspace_id"]
        email = f"admin-{key}-{uuid.uuid4().hex[:6]}@example.com"
        admin_id = services.add_workspace_owner(db_conn, workspace_slug=slug, email=email)["user"][
            "user_id"
        ]
        services.set_enabled_capabilities(
            db_conn, workspace_id=ws_id, user_id=admin_id, enabled_capabilities=TEAM_CAPS
        )
        db.set_user_password_hash(
            db_conn, user_id=admin_id, password_hash=passwords.hash_password(PASSWORD)
        )
        out[key] = {"workspace_id": str(ws_id), "admin_email": email}
        if key == "a":
            for role in ("editor", "viewer"):
                role_email = f"{role}-{uuid.uuid4().hex[:6]}@example.com"
                user_id = db.create_or_get_user(db_conn, email=role_email)["user_id"]
                services.set_workspace_member_role(
                    db_conn,
                    workspace_id=ws_id,
                    actor_user_id=admin_id,
                    target_user_id=user_id,
                    role=role,
                )
                db.set_user_password_hash(
                    db_conn, user_id=user_id, password_hash=passwords.hash_password(PASSWORD)
                )
                out[key][f"{role}_email"] = role_email
    db_conn.commit()
    return out


def _client(monkeypatch: pytest.MonkeyPatch) -> TestClient:
    from engine.api.app import create_api_app

    monkeypatch.setenv("APP_ENV", "development")
    return TestClient(create_api_app())


def _login(client: TestClient, email: str) -> dict[str, str]:
    resp = client.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD})
    assert resp.status_code == 200
    return {"X-CSRF-Token": resp.cookies["macy_csrf"]}


def _put(client: TestClient, hdrs: dict[str, str], ws_id: str, color: Any) -> Any:
    return client.put(URL, json={"workspace_id": ws_id, "color": color}, headers=hdrs)


def _me_color(client: TestClient, ws_id: str) -> Any:
    me = client.get("/api/v1/auth/me").json()
    (found,) = [w for w in me["workspaces"] if str(w["workspace_id"]) == ws_id]
    return found.get("color", "<missing>")


def _capabilities(client: TestClient, ws_id: str) -> Any:
    resp = client.get("/api/v1/capabilities", params={"workspace_id": ws_id})
    return resp.json()["enabled_capabilities"]


def test_admin_sets_and_clears_workspace_color(
    two: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    ws = two["a"]["workspace_id"]
    with _client(monkeypatch) as client:
        hdrs = _login(client, two["a"]["admin_email"])
        assert _me_color(client, ws) is None
        resp = _put(client, hdrs, ws, "#0F766E")
        assert resp.status_code == 200
        assert resp.json() == {"color": "#0f766e"}
        assert _me_color(client, ws) == "#0f766e"
        assert _capabilities(client, ws) == TEAM_CAPS
        cleared = _put(client, hdrs, ws, None)
        assert cleared.status_code == 200
        assert cleared.json() == {"color": None}
        assert _me_color(client, ws) is None
        assert _capabilities(client, ws) == TEAM_CAPS


def test_editor_and_viewer_are_refused_workspace_color(
    two: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    ws = two["a"]["workspace_id"]
    with _client(monkeypatch) as admin:
        admin_hdrs = _login(admin, two["a"]["admin_email"])
        assert _put(admin, admin_hdrs, ws, "#0f766e").json() == {"color": "#0f766e"}
        for role in ("editor", "viewer"):
            with _client(monkeypatch) as client:
                hdrs = _login(client, two["a"][f"{role}_email"])
                resp = _put(client, hdrs, ws, "#a8204a")
                assert resp.status_code == 403, role
                assert resp.json()["code"] == "PERMISSION_DENIED", role
                assert _me_color(client, ws) == "#0f766e", role


@pytest.mark.parametrize("bad", ["red", "#fff", "#12345g", "#0f766e; x", ""])
def test_invalid_workspace_color_is_refused(
    two: dict[str, Any], monkeypatch: pytest.MonkeyPatch, bad: str
) -> None:
    ws = two["a"]["workspace_id"]
    with _client(monkeypatch) as client:
        hdrs = _login(client, two["a"]["admin_email"])
        assert _put(client, hdrs, ws, "#0f766e").status_code == 200
        resp = _put(client, hdrs, ws, bad)
        assert resp.status_code == 400, bad
        # A body without the field must not clear the saved colour.
        assert client.put(URL, json={"workspace_id": ws}, headers=hdrs).status_code == 422
        assert _me_color(client, ws) == "#0f766e"


def test_workspace_color_stays_in_its_workspace(
    two: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    a, b = two["a"]["workspace_id"], two["b"]["workspace_id"]
    with _client(monkeypatch) as client_a, _client(monkeypatch) as client_b:
        hdrs_a = _login(client_a, two["a"]["admin_email"])
        hdrs_b = _login(client_b, two["b"]["admin_email"])
        assert _put(client_b, hdrs_b, b, "#475569").status_code == 200
        refused = _put(client_a, hdrs_a, b, "#a8204a")
        assert refused.status_code == 403
        assert refused.json()["code"] == "PERMISSION_DENIED"
        own = _put(client_a, hdrs_a, a, "#a8204a")
        assert own.status_code == 200
        assert _me_color(client_a, a) == "#a8204a"
        assert _me_color(client_b, b) == "#475569"


def test_workspace_color_change_is_audited_with_before_and_after(
    db_conn: psycopg.Connection[Any],
) -> None:
    slug = f"ws-colour-audit-{uuid.uuid4().hex[:8]}"
    ws = services.create_workspace(db_conn, slug=slug, name="Colour audit")["workspace_id"]
    admin = services.add_workspace_owner(db_conn, workspace_slug=slug, email=f"{slug}@example.com")[
        "user"
    ]["user_id"]
    for color in ("#0F766E", None):
        services.set_workspace_color(db_conn, workspace_id=ws, user_id=admin, color=color)

    rows = [
        row
        for row in db.list_events(db_conn, workspace_id=ws, event_type="settings.changed")
        if row["entity_type"] == "workspace"
    ]
    assert {str(row["actor_user_id"]) for row in rows} <= {str(admin)}
    payloads = [row["payload"] for row in rows]
    assert len(payloads) == 2
    assert {"before": {"color": None}, "after": {"color": "#0f766e"}} in payloads
    assert {"before": {"color": "#0f766e"}, "after": {"color": None}} in payloads


def _audit_workspace(db_conn: psycopg.Connection[Any]) -> tuple[uuid.UUID, uuid.UUID]:
    slug = f"ws-colour-tx-{uuid.uuid4().hex[:8]}"
    ws = services.create_workspace(db_conn, slug=slug, name="Colour tx")["workspace_id"]
    owner = services.add_workspace_owner(db_conn, workspace_slug=slug, email=f"{slug}@example.com")
    return ws, owner["user"]["user_id"]


def test_two_saves_at_once_record_the_colour_each_one_replaced(
    db_conn: psycopg.Connection[Any],
) -> None:
    ws, admin = _audit_workspace(db_conn)
    with db.get_connection(TEST_DATABASE_URL) as other:
        second = threading.Thread(
            target=services.set_workspace_color,
            args=(other,),
            kwargs={"workspace_id": ws, "user_id": admin, "color": "#a8204a"},
        )
        with db_conn.transaction():
            services.set_workspace_color(db_conn, workspace_id=ws, user_id=admin, color="#0f766e")
            second.start()
            _wait_for_lock(other.info.backend_pid)
        second.join(timeout=10)
    assert not second.is_alive()

    payloads = [
        row["payload"]
        for row in db.list_events(db_conn, workspace_id=ws, event_type="settings.changed")
        if row["entity_type"] == "workspace"
    ]
    assert {"before": {"color": "#0f766e"}, "after": {"color": "#a8204a"}} in payloads


def _wait_for_lock(pid: int) -> None:
    with db.get_connection(TEST_DATABASE_URL) as watcher:
        for _ in range(500):
            row = watcher.execute(
                "SELECT wait_event_type FROM pg_stat_activity WHERE pid = %s", (pid,)
            ).fetchone()
            if row is not None and row[0] == "Lock":
                return
            time.sleep(0.01)
    pytest.fail("the second save never waited for the first one")


def test_workspace_color_is_not_written_when_the_audit_event_fails(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    ws, admin = _audit_workspace(db_conn)
    assert db_conn.autocommit  # without a transaction the write alone would stay

    def fail(*args: Any, **kwargs: Any) -> None:
        raise RuntimeError("audit store is down")

    monkeypatch.setattr(events, "emit", fail)
    with pytest.raises(RuntimeError, match="audit store is down"):
        services.set_workspace_color(db_conn, workspace_id=ws, user_id=admin, color="#0f766e")
    assert "color" not in (db.get_workspace_config(db_conn, workspace_id=ws) or {})
