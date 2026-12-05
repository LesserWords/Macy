"""Shared abuse-case harness: workspace actions and credential writers (H1-02, H2-04, ADR-037)."""

from __future__ import annotations

import ast
import inspect
import re
import uuid
from collections.abc import Callable
from decimal import Decimal
from pathlib import Path
from typing import Any

from engine import services

ENGINE = Path(services.__file__).resolve().parent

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


def workspace_actions() -> dict[str, Callable[..., Any]]:
    """Return every public service that acts on a workspace for an acting user."""
    actions: dict[str, Callable[..., Any]] = {}
    for name, fn in inspect.getmembers(services, inspect.isfunction):
        if name.startswith("_") or fn.__module__ != "engine.services":
            continue
        params = inspect.signature(fn).parameters
        has_actor = "user_id" in params or "actor_user_id" in params
        if has_actor and "workspace_id" in params and name not in NOT_WORKSPACE_ACTIONS:
            actions[name] = fn
    return actions


def call_as(fn: Callable[..., Any], conn: Any, ws_id: uuid.UUID, user_id: uuid.UUID) -> Any:
    """Call `fn` on `ws_id` as `user_id`, filling other required parameters with dummies."""
    kwargs: dict[str, Any] = {"workspace_id": ws_id}
    for pname, param in inspect.signature(fn).parameters.items():
        if pname in ("conn", "workspace_id"):
            continue
        if pname in ("user_id", "actor_user_id"):
            kwargs[pname] = user_id
        elif param.default is inspect.Parameter.empty:
            kwargs[pname] = _DUMMIES.get(pname, uuid.uuid4() if pname.endswith("_id") else "x")
    return fn(conn, **kwargs)


# --- Credential writers (identity proof) ---

_CREDENTIAL_SQL = re.compile(
    r"(INSERT\s+INTO|UPDATE|DELETE\s+FROM)\s+(public\.)?"
    r"(workspace_invites|user_mcp_tokens|mcp_oauth_clients|mcp_oauth_grants|user_sessions)\b"
    r"|UPDATE\s+(public\.)?users\b[^;]*password_hash",
    re.IGNORECASE | re.DOTALL,
)

# How each public credential writer proves identity:
#   actor          -> listed in services.ACTION_ROLES (role + tenant checked by `_authorized`)
#   secret         -> needs a secret (token, password); a wrong one never succeeds
#   oauth-provider -> called only by engine/mcp/oauth.py after the MCP SDK checks the client/PKCE
#   session        -> called only by engine/api/consent.py after the Studio session + CSRF check
#   sign-in        -> called only by engine/api/routes_auth.py (after the password check, or
#                     with the session cookie on sign-out)
#   operator       -> CLI or internal only; no caller in engine/api, engine/mcp, or app.py
#   first-boot     -> refuses once any workspace exists
CREDENTIAL_WRITERS: dict[str, str] = {
    "accept_workspace_invite": "secret",
    "approve_oauth_consent": "session",
    "bootstrap_onboarding": "first-boot",
    "create_oauth_pending_request": "oauth-provider",
    "create_user_mcp_token": "actor",
    "create_user_session": "sign-in",
    "create_workspace_invite": "actor",
    "end_user_session": "sign-in",
    "exchange_oauth_authorization_code": "oauth-provider",
    "exchange_oauth_refresh_token": "oauth-provider",
    "load_oauth_refresh_token": "oauth-provider",
    "register_oauth_client": "oauth-provider",
    "revoke_oauth_token": "oauth-provider",
    "revoke_user_mcp_token": "actor",
    "revoke_workspace_invite": "actor",
    "set_local_password": "operator",
    "verify_user_mcp_token": "secret",
}


def _top_functions(path: Path) -> dict[str, ast.FunctionDef]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    return {n.name: n for n in tree.body if isinstance(n, ast.FunctionDef)}


def _calls(fn: ast.FunctionDef) -> set[tuple[str, str]]:
    out: set[tuple[str, str]] = set()
    for node in ast.walk(fn):
        if not isinstance(node, ast.Call):
            continue
        target = node.func
        if isinstance(target, ast.Attribute) and isinstance(target.value, ast.Name):
            out.add((target.value.id, target.attr))
        elif isinstance(target, ast.Name):
            out.add(("services", target.id))
    return out


def credential_writers() -> set[str]:
    """Public services that write a password hash, token, invite, or OAuth grant (AST scan)."""
    db_writers = {
        name
        for name, fn in _top_functions(ENGINE / "db.py").items()
        if any(
            isinstance(c, ast.Constant)
            and isinstance(c.value, str)
            and _CREDENTIAL_SQL.search(c.value)
            for c in ast.walk(fn)
        )
    }
    funcs = _top_functions(ENGINE / "services.py")
    writers: set[str] = set()
    grew = True
    while grew:
        before = len(writers)
        writers |= {
            name
            for name, fn in funcs.items()
            if any(
                (mod == "db" and attr in db_writers) or (mod == "services" and attr in writers)
                for mod, attr in _calls(fn)
            )
        }
        grew = len(writers) > before
    return {name for name in writers if not name.startswith("_")}


def callers_outside_services(name: str) -> set[str]:
    """Files under engine/ (plus app.py) that call `services.<name>`."""
    roots = [*ENGINE.rglob("*.py"), ENGINE.parent / "app.py"]
    needle = re.compile(rf"\bservices\.{re.escape(name)}\b")
    return {
        path.relative_to(ENGINE.parent).as_posix()
        for path in roots
        if path.name != "services.py" and needle.search(path.read_text(encoding="utf-8"))
    }
