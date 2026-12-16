"""M18-06 Red->Green tests: every new service has a role; only pipeline services a capability."""

from __future__ import annotations

from engine import services

READ = ("admin", "editor", "viewer")

# service -> (ACTION_ROLES entry, capability slug or None for core)
NEW_SERVICES: dict[str, tuple[tuple[str, ...], str | None]] = {
    "list_publications": (READ, None),
}


def test_new_services_have_role_and_capability() -> None:
    placed = {
        name: (services.ACTION_ROLES.get(name), services.ACTION_CAPABILITY.get(name))
        for name in NEW_SERVICES
    }
    assert placed == NEW_SERVICES
