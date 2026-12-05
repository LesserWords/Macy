"""H1-02 Red->Green tests: central RBAC action policy, deny-by-default (ADR-037, #38)."""

from __future__ import annotations

import inspect
import uuid
from collections.abc import Callable
from decimal import Decimal
from typing import Any

import psycopg
import pytest

from engine import db, services

# Workspace-scoped helpers or user-scoped calls that are not workspace actions.
NOT_WORKSPACE_ACTIONS = frozenset(
    {
        "require_member",
        "require_role",
        "add_workspace_owner",  # operator CLI bootstrap; no acting member
        "run_week",  # resolves workspace by identifier, delegates to run_now
        "set_user_ui_locale",  # user preference, not workspace data
    }
)

# Dummy values for required parameters; authorization must run before they are used.
_DUMMIES: dict[str, Any] = {
    "decision": "approved",
    "role": "editor",
    "email": "nobody@example.com",
    "findings": ["x"],
    "documents": [],
    "enabled_capabilities": ["core-compliance"],
    "event_types": ["run.completed"],
    "locales": ["en-US"],
    "monthly_cap_usd": Decimal("1"),
    "run_cap_usd": Decimal("1"),
    "articles_per_week": 1,
    "enabled": True,
    "yaml_text": "voice: x\npositioning: y\n",
}


def _workspace_actions() -> dict[str, Callable[..., Any]]:
    actions: dict[str, Callable[..., Any]] = {}
    for name, fn in inspect.getmembers(services, inspect.isfunction):
        if name.startswith("_") or fn.__module__ != "engine.services":
            continue
        params = inspect.signature(fn).parameters
        has_actor = "user_id" in params or "actor_user_id" in params
        if has_actor and "workspace_id" in params and name not in NOT_WORKSPACE_ACTIONS:
            actions[name] = fn
    return actions


def _call_as(fn: Callable[..., Any], conn: Any, ws_id: uuid.UUID, user_id: uuid.UUID) -> Any:
    kwargs: dict[str, Any] = {"workspace_id": ws_id}
    for pname, param in inspect.signature(fn).parameters.items():
        if pname in ("conn", "workspace_id"):
            continue
        if pname in ("user_id", "actor_user_id"):
            kwargs[pname] = user_id
        elif param.default is inspect.Parameter.empty:
            kwargs[pname] = _DUMMIES.get(pname, uuid.uuid4() if pname.endswith("_id") else "x")
    return fn(conn, **kwargs)


@pytest.fixture
def team_ws(db_conn: psycopg.Connection[Any]) -> dict[str, Any]:
    slug = f"ws-h1-rbac-{uuid.uuid4().hex[:8]}"
    ws = services.create_workspace(db_conn, slug=slug, name="H1 RBAC")
    ws_id = ws["workspace_id"]
    admin = services.add_workspace_owner(
        db_conn, workspace_slug=slug, email=f"a-{uuid.uuid4().hex[:6]}@example.com"
    )["user"]["user_id"]
    services.set_enabled_capabilities(
        db_conn,
        workspace_id=ws_id,
        user_id=admin,
        enabled_capabilities=["core-compliance", "editorial-pipeline", "team-collab"],
    )
    ids: dict[str, Any] = {"workspace_id": ws_id, "admin": admin}
    for role in ("editor", "viewer"):
        user = db.create_or_get_user(db_conn, email=f"{role}-{uuid.uuid4().hex[:6]}@example.com")
        services.set_workspace_member_role(
            db_conn,
            workspace_id=ws_id,
            actor_user_id=admin,
            target_user_id=user["user_id"],
            role=role,
        )
        ids[role] = user["user_id"]
    return ids


def test_every_workspace_action_has_exactly_one_policy_entry() -> None:
    """Completeness: no public workspace service may skip the central policy table."""
    actions = set(_workspace_actions())
    policy = set(services.ACTION_ROLES)
    assert actions - policy == set(), "services missing from ACTION_ROLES"
    assert policy - actions == set(), "ACTION_ROLES entries without a service"
    for action, roles in services.ACTION_ROLES.items():
        assert "admin" in roles, action
        assert set(roles) <= {"admin", "editor", "viewer"}, action


@pytest.mark.parametrize("role", ["viewer", "editor"])
def test_roles_are_denied_every_action_outside_their_policy(
    db_conn: psycopg.Connection[Any], team_ws: dict[str, Any], role: str
) -> None:
    """Deny-by-default: each action rejects roles the policy omits, before doing any work."""
    denied = [a for a, roles in services.ACTION_ROLES.items() if role not in roles]
    assert denied, f"{role} must be denied at least one action"
    leaked = []
    for action in denied:
        try:
            _call_as(_workspace_actions()[action], db_conn, team_ws["workspace_id"], team_ws[role])
        except PermissionError:
            continue
        except Exception as exc:  # noqa: BLE001 - any other outcome means work ran first
            leaked.append(f"{action}: {type(exc).__name__}")
        else:
            leaked.append(f"{action}: allowed")
    assert leaked == []


def test_viewer_is_read_only_and_editor_keeps_daily_work() -> None:
    """Role matrix: viewer reads only; editor runs editorial work; brand/source are admin."""
    roles = services.ACTION_ROLES
    for action in (
        "run_mcp_research",
        "score_mcp_topics",
        "verify_claims",
        "generate_mcp_draft",
        "import_external_draft",
        "ingest_external_research",
        "revise_draft",
        "run_url_audit",
        "adapt_draft_for_workspace",
    ):
        assert "viewer" not in roles[action], action
        assert "editor" in roles[action], action
    for action in ("autoseed_from_url", "save_brand", "import_brand_fixture_yaml", "save_source"):
        assert roles[action] == ("admin",), action
    for action in ("list_drafts", "get_draft", "list_topics_for_approval", "cost_summary"):
        assert "viewer" in roles[action], action


def test_editor_is_not_denied_its_write_actions(
    db_conn: psycopg.Connection[Any], team_ws: dict[str, Any]
) -> None:
    """Editor keeps daily work: write-tier actions never raise PermissionError for editors."""
    allowed = [a for a, roles in services.ACTION_ROLES.items() if roles == ("admin", "editor")]
    assert allowed
    blocked = []
    for action in allowed:
        try:
            _call_as(
                _workspace_actions()[action], db_conn, team_ws["workspace_id"], team_ws["editor"]
            )
        except PermissionError as exc:
            blocked.append(f"{action}: {exc}")
        except Exception:  # noqa: BLE001, S112 - dummy inputs may fail after authorization
            continue
    assert blocked == []


def test_viewer_token_cannot_import_draft_over_mcp(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    """MCP parity: a viewer personal access token is denied write tools."""
    from starlette.testclient import TestClient

    from engine.mcp.server import create_mcp_server
    from tests.test_m14_01_user_mcp_tokens import (
        _extract_mcp_result,
        _post_mcp_jsonrpc,
        _seed_remote_mcp_workspace,
    )

    bed = _seed_remote_mcp_workspace(db_conn, "h1parity")
    token = str(
        services.create_user_mcp_token(
            db_conn,
            workspace_id=bed["workspace_id"],
            user_id=bed["viewer_id"],
            name="Viewer",
        )["token"]
    )
    db_conn.commit()
    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.delenv("MCP_AUTH_TOKEN", raising=False)
    monkeypatch.delenv("MCP_ACTOR_EMAIL", raising=False)
    app = create_mcp_server(transport="streamable-http").create_http_app(host="127.0.0.1")

    with TestClient(app, base_url="http://127.0.0.1:8765") as client:
        init = _post_mcp_jsonrpc(
            client,
            token=token,
            payload={
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {
                    "protocolVersion": "2025-03-26",
                    "capabilities": {},
                    "clientInfo": {"name": "h1-viewer", "version": "1.0"},
                },
            },
        )
        session = init.headers.get("mcp-session-id")
        _post_mcp_jsonrpc(
            client,
            token=token,
            session_id=session,
            payload={"jsonrpc": "2.0", "method": "notifications/initialized"},
        )
        resp = _post_mcp_jsonrpc(
            client,
            token=token,
            session_id=session,
            payload={
                "jsonrpc": "2.0",
                "id": 2,
                "method": "tools/call",
                "params": {
                    "name": "macy_import_draft",
                    "arguments": {
                        "workspace_id": str(bed["workspace_id"]),
                        "body_md": "# Viewer draft\n\nBody.",
                        "topic": "viewer",
                        "offline": True,
                    },
                },
            },
        )
    body = _extract_mcp_result(resp)
    assert body["result"]["structuredContent"]["error"] == "PERMISSION_DENIED"
