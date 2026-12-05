"""Spec and ADR traceability check (H2-05): stub until green."""

from __future__ import annotations

from pathlib import Path


def scenario_violations(root: Path) -> list[str]:
    """Scenarios in started OpenSpec changes that name no existing test."""
    del root
    return []


def claim_violations(root: Path) -> list[str]:
    """ADR `macy-claims` entries that do not match Compose or engine config."""
    del root
    return []
