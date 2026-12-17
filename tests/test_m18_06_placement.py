"""M18-06: every new service has a role, and only pipeline services a capability (ADR-042)."""

from __future__ import annotations

from typing import Any

import psycopg
import pytest

from engine import services

# service -> (ACTION_ROLES entry, owning capability or None for core)
PLACEMENT: dict[str, tuple[tuple[str, ...], str | None]] = {
    "build_ai_action": (("admin", "editor", "viewer"), None),
    "build_brief_ai_action": (("admin", "editor", "viewer"), "editorial-pipeline"),
    "get_brief_for_idea": (("admin", "editor", "viewer"), "editorial-pipeline"),
    "preview_write_draft": (("admin", "editor", "viewer"), "editorial-pipeline"),
    "run_brief_ai_action": (("admin", "editor"), "editorial-pipeline"),
    "write_brief_draft": (("admin", "editor"), "editorial-pipeline"),
    "propose_draft_edit": (("admin", "editor"), None),
    "accept_ai_proposal": (("admin", "editor"), None),
    "discard_ai_proposal": (("admin", "editor"), None),
    "list_ai_proposals": (("admin", "editor", "viewer"), None),
    "estimate_campaign_cost": (("admin", "editor", "viewer"), "editorial-pipeline"),
    "preview_verify_claims": (("admin", "editor", "viewer"), "editorial-pipeline"),
    "list_publications": (("admin", "editor", "viewer"), None),
    "rerun_stage": (("admin", "editor"), "editorial-pipeline"),
    "run_ai_action": (("admin", "editor"), None),
    "verify_workspace_sources": (("admin",), "editorial-pipeline"),
}


def test_new_services_have_role_and_capability() -> None:
    for service, (roles, capability) in PLACEMENT.items():
        assert services.ACTION_ROLES.get(service) == roles, service
        assert services.ACTION_CAPABILITY.get(service) == capability, service


def test_draft_action_rejects_brief_kind(db_conn: psycopg.Connection[Any]) -> None:
    """A brief kind sent to the draft service names the brief service (ADR-042)."""
    from tests.test_m18_06_ai_actions import _bed, _preview

    bed = _bed(db_conn)
    for kind in ("regenerate_brief", "revise_brief"):
        with pytest.raises(ValueError, match="build_brief_ai_action"):
            _preview(db_conn, bed, kind=kind)
        with pytest.raises(ValueError, match="build_brief_ai_action"):
            services.run_ai_action(
                db_conn,
                workspace_id=bed["workspace_id"],
                draft_id=bed["draft_id"],
                user_id=bed["editor"]["user_id"],
                kind=kind,
                target="integrated",
                confirm_unknown_cost=True,
            )


def test_brief_actions_need_editorial_pipeline(db_conn: psycopg.Connection[Any]) -> None:
    """With `editorial-pipeline` off, every brief service fails before a call."""
    from tests.test_m18_06_brief import test_m18_06_brief_actions_need_editorial_pipeline as case

    case(db_conn)
