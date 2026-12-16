"""M18-06: every new service has a role, and only pipeline services a capability (ADR-042)."""

from __future__ import annotations

from engine import services

# service -> (ACTION_ROLES entry, owning capability or None for core)
PLACEMENT: dict[str, tuple[tuple[str, ...], str | None]] = {
    "build_ai_action": (("admin", "editor", "viewer"), None),
    "estimate_campaign_cost": (("admin", "editor", "viewer"), "editorial-pipeline"),
    "preview_verify_claims": (("admin", "editor", "viewer"), "editorial-pipeline"),
    "list_publications": (("admin", "editor", "viewer"), None),
    "rerun_stage": (("admin", "editor"), "editorial-pipeline"),
    "verify_workspace_sources": (("admin",), "editorial-pipeline"),
}


def test_new_services_have_role_and_capability() -> None:
    for service, (roles, capability) in PLACEMENT.items():
        assert services.ACTION_ROLES.get(service) == roles, service
        assert services.ACTION_CAPABILITY.get(service) == capability, service
