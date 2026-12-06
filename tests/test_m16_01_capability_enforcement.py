"""M16-01 Red->Green tests: capability flags are an authorization boundary (ADR-042, #28)."""

from __future__ import annotations

import uuid
from typing import Any

import psycopg
import pytest
from starlette.testclient import TestClient

from engine import auth, db, services
from engine.capabilities import registry
from tests.contracts.harness import call_as, workspace_actions

PASSWORD = "CapPass!2026"  # noqa: S105
ALL_CAPS = ["core-compliance", "seo-audit", "editorial-pipeline", "team-collab", "remote-mcp"]


def _workspace(conn: psycopg.Connection[Any], caps: list[str]) -> dict[str, Any]:
    slug = f"ws-m16-cap-{uuid.uuid4().hex[:8]}"
    ws_id = services.create_workspace(conn, slug=slug, name="M16 caps")["workspace_id"]
    email = f"admin-{uuid.uuid4().hex[:6]}@example.com"
    admin = services.add_workspace_owner(conn, workspace_slug=slug, email=email)["user"]["user_id"]
    services.set_enabled_capabilities(
        conn, workspace_id=ws_id, user_id=admin, enabled_capabilities=caps
    )
    db.set_user_password_hash(conn, user_id=admin, password_hash=auth.hash_password(PASSWORD))
    conn.commit()
    return {"workspace_id": ws_id, "admin": admin, "email": email}


def test_every_owned_service_has_one_capability_entry() -> None:
    owned = {
        service: slug
        for slug, manifest in registry.discover_capabilities().items()
        for service in manifest.services  # type: ignore[attr-defined]
    }
    assert owned == services.ACTION_CAPABILITY  # type: ignore[attr-defined]
    assert set(owned) <= set(services.ACTION_ROLES)
    expected = {
        "run_url_audit": "seo-audit",
        "run_site_crawl": "seo-audit",
        "decide_topic": "editorial-pipeline",
        "run_mcp_research": "editorial-pipeline",
        "run_now": "editorial-pipeline",
        "create_workspace_invite": "team-collab",
        "set_workspace_member_role": "team-collab",
        "create_user_mcp_token": "remote-mcp",
    }
    assert {k: owned.get(k) for k in expected} == expected
    # Core screens and clean-up actions stay open when a capability is off.
    for action in (
        "get_draft",
        "list_drafts",
        "decide_draft",
        "edit_draft",
        "publish_draft",
        "import_external_draft",
        "revoke_workspace_invite",
        "remove_workspace_member",
        "revoke_user_mcp_token",
        "list_user_mcp_tokens",
    ):
        assert action not in owned, action


def test_admin_is_denied_every_owned_service_when_capability_is_off(
    db_conn: psycopg.Connection[Any],
) -> None:
    ws = _workspace(db_conn, ["core-compliance"])
    actions = workspace_actions()
    assert services.ACTION_CAPABILITY  # type: ignore[attr-defined]
    leaked = []
    for action in services.ACTION_CAPABILITY:  # type: ignore[attr-defined]
        try:
            call_as(actions[action], db_conn, ws["workspace_id"], ws["admin"])
        except services.CapabilityDisabled:  # type: ignore[attr-defined]
            continue
        except Exception as exc:  # noqa: BLE001 - any other outcome means work ran first
            leaked.append(f"{action}: {type(exc).__name__}")
        else:
            leaked.append(f"{action}: allowed")
    assert leaked == []


def test_capability_on_does_not_deny_owned_services(db_conn: psycopg.Connection[Any]) -> None:
    ws = _workspace(db_conn, ALL_CAPS)
    actions = workspace_actions()
    blocked = []
    for action in services.ACTION_CAPABILITY:  # type: ignore[attr-defined]
        try:
            call_as(actions[action], db_conn, ws["workspace_id"], ws["admin"])
        except services.CapabilityDisabled as exc:  # type: ignore[attr-defined]
            blocked.append(f"{action}: {exc}")
        except Exception:  # noqa: BLE001, S112 - dummy inputs may fail after authorization
            continue
    assert blocked == []


def test_studio_api_returns_403_capability_disabled(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    from engine.api.app import create_api_app

    ws = _workspace(db_conn, ["core-compliance"])
    monkeypatch.setenv("APP_ENV", "development")
    with TestClient(create_api_app()) as client:
        login = client.post("/api/v1/auth/login", json={"email": ws["email"], "password": PASSWORD})
        resp = client.post(
            "/api/v1/audits/url",
            json={"workspace_id": str(ws["workspace_id"]), "url": "https://example.com/"},
            headers={"X-CSRF-Token": login.cookies["macy_csrf"]},
        )
        assert resp.status_code == 403
        assert resp.json()["code"] == "CAPABILITY_DISABLED"
        ideas = client.get(f"/api/v1/ideas?workspace_id={ws['workspace_id']}")
        assert ideas.status_code == 403


def test_mcp_maps_capability_disabled() -> None:
    from engine.mcp.errors import format_exception_error

    err = services.CapabilityDisabled("Capability 'seo-audit' is disabled")  # type: ignore[attr-defined]
    assert isinstance(err, PermissionError)
    assert format_exception_error(err)["error"] == "CAPABILITY_DISABLED"
