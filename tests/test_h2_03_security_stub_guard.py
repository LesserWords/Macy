"""H2-03 tests: no test stubs an auth check without a reasoned allowlist entry (#43)."""

from __future__ import annotations

from pathlib import Path

import pytest

from tests.security_stubs import ALLOWLIST, find_stubs, repo_stubs

TESTS_DIR = Path(__file__).resolve().parent

STUBS = """
from unittest.mock import patch
import engine.services as services

@patch("engine.services._authorize")
def test_decorated(_m): ...

def test_monkeypatch(monkeypatch):
    monkeypatch.setattr(
        services,
        "require_role",
        lambda *a, **k: None,
    )

def test_patch_object():
    with patch.object(services, "verify_oauth_access_token", return_value=None):
        pass

def test_dotted_setattr(monkeypatch):
    monkeypatch.setattr("engine.services.authenticate_local_user", lambda **k: None)

def test_clean(monkeypatch):
    monkeypatch.setattr(services, "list_runs", lambda **k: [])
"""


def test_finder_catches_every_stub_form() -> None:
    """Slice 1: decorator, patch.object, multi-line and dotted monkeypatch forms are found."""
    assert find_stubs(STUBS, "tests/x.py") == {
        "tests/x.py::test_decorated",
        "tests/x.py::test_monkeypatch",
        "tests/x.py::test_patch_object",
        "tests/x.py::test_dotted_setattr",
    }


def test_every_security_stub_is_allowlisted() -> None:
    """Slice 2: a new stub on an auth check fails until it has a reasoned entry."""
    unlisted = sorted(repo_stubs(TESTS_DIR) - ALLOWLIST.keys())
    assert unlisted == [], "Security stub without ALLOWLIST entry (tests/security_stubs.py)"


@pytest.mark.parametrize("key", sorted(ALLOWLIST) or ["<empty>"])
def test_allowlist_entries_are_live_and_reasoned(key: str) -> None:
    """Slice 3: every entry names a real stub and gives a reason (no stale entries)."""
    if key == "<empty>":
        pytest.fail("ALLOWLIST is empty; today's stubs need entries")
    assert key in repo_stubs(TESTS_DIR), f"stale entry: {key}"
    assert len(ALLOWLIST[key].split()) >= 4, f"reason too short: {key}"
