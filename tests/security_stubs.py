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
        "_execute_require_member",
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
ALLOWLIST: dict[str, str] = {
    "tests/test_adapt_brand.py::test_adapt_draft_for_workspace_missing_brand_and_managed_conn": (
        "Unit test on a fake connection; roles are covered by test_h1_02_rbac_action_policy."
    ),
    "tests/test_adapt_brand.py::test_adapt_draft_for_workspace_unit_rebinds_claims_and_isolates_tenant": (  # noqa: E501
        "Unit test on a fake connection; roles are covered by test_h1_02_rbac_action_policy."
    ),
    "tests/test_capabilities.py::test_switchboard_persists_capabilities_and_protects_core": (
        "Forces the low role viewer to reach the denial branch; grants no access."
    ),
    "tests/test_draft_review.py::test_decide_draft_managed_conn_and_non_approver_refused_f15_ac5": (
        "Forces the low role viewer to reach the denial branch; grants no access."
    ),
    "tests/test_format_slug_validation.py::test_import_external_draft_refuses_bad_format_slug": (  # noqa: E501
        "Unit test on a fake connection; roles are covered by test_h1_02_rbac_action_policy."
    ),
    "tests/test_format_slug_validation.py::test_adapt_draft_for_workspace_refuses_bad_format_slug": (  # noqa: E501
        "Unit test on a fake connection; roles are covered by test_h1_02_rbac_action_policy."
    ),
    "tests/test_format_slug_validation.py::test_known_format_slug_still_reaches_import": (  # noqa: E501
        "Unit test on a fake connection; roles are covered by test_h1_02_rbac_action_policy."
    ),
    "tests/test_format_slug_validation.py::test_stateless_mcp_tools_refuse_bad_format_slug": (  # noqa: E501
        "Unit test on a fake connection; roles are covered by test_h1_02_rbac_action_policy."
    ),
    "tests/test_inventory.py::test_import_sitemap_permissions_and_validation": (
        "Forces the low role viewer to reach the denial branch; grants no access."
    ),
    "tests/test_m10_01_draft_schema_and_evaluator.py::test_execute_import_external_draft_passes_offline_to_evaluate": (  # noqa: E501
        "Unit test on a fake connection; roles are covered by test_h1_02_rbac_action_policy."
    ),
    "tests/test_m10_01_draft_schema_and_evaluator.py::test_import_external_draft_forwards_offline_flag": (  # noqa: E501
        "Unit test on a fake connection; roles are covered by test_h1_02_rbac_action_policy."
    ),
    "tests/test_m10_03_brief_overrides_and_cli.py::test_execute_get_or_create_mcp_brief_regenerates_when_format_or_funnel_differs": (  # noqa: E501
        "Unit test on a fake connection; roles are covered by test_h1_02_rbac_action_policy."
    ),
    "tests/test_m12_04_diff_coverage.py::test_bulk_reject_topics_guards_and_managed_connection": (
        "Covers argument guards and the managed connection; denial is asserted first in the same test."  # noqa: E501
    ),
    "tests/test_services.py::test_get_workspace_for_member_authorization": (
        "Membership denial is asserted first; the stub reaches the missing-workspace error."
    ),
    "tests/test_topic_approval.py::test_validate_topic_approver_edge_cases": (
        "Forces the low role viewer to reach the denial branch; grants no access."
    ),
    "tests/test_webhooks.py::test_services_validation_and_permissions": (
        "Forces the low role viewer to reach the denial branch; grants no access."
    ),
}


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
