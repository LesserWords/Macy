"""Security-stub guard: find tests that replace auth checks (H2-03, ADR-018).

A stub on an authorization or authentication function makes a test pass without the check.
Each stub must be listed in `ALLOWLIST` with a reason; a test that checks access must not stub.
"""

from __future__ import annotations

import ast
from pathlib import Path

GUARDED = frozenset(
    {
        "require_member",
        "require_role",
        "_authorize",
        "authenticate_local_user",
        "verify_user_mcp_token",
        "verify_oauth_access_token",
        "load_oauth_authorization_code",
        "load_oauth_refresh_token",
    }
)
_PATCHERS = frozenset({"patch", "object", "setattr", "setitem"})

# "tests/<file>.py::<test function>" -> why the stub does not hide an access check.
ALLOWLIST: dict[str, str] = {}


def _guarded_target(call: ast.Call) -> str | None:
    func = call.func
    name = func.attr if isinstance(func, ast.Attribute) else getattr(func, "id", "")
    if name not in _PATCHERS:
        return None
    for arg in call.args[:2]:
        if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
            leaf = arg.value.rsplit(".", 1)[-1]
            if leaf in GUARDED:
                return leaf
    return None


def find_stubs(source: str, path: str) -> set[str]:
    """Return `path::function` for every function whose body or decorators stub a guarded name."""
    found: set[str] = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
            calls = (c for c in ast.walk(node) if isinstance(c, ast.Call))
            if any(_guarded_target(c) for c in calls):
                found.add(f"{path}::{node.name}")
    return found


def repo_stubs(tests_dir: Path) -> set[str]:
    """Scan every test module under `tests_dir` (paths relative to its parent)."""
    root = tests_dir.parent
    return {
        key
        for path in sorted(tests_dir.rglob("*.py"))
        if path.name != "security_stubs.py"
        for key in find_stubs(path.read_text(encoding="utf-8"), path.relative_to(root).as_posix())
    }
