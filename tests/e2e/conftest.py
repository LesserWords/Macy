"""Pytest fixtures for multi-mode seasonal MOFU editorial E2E suites."""

from __future__ import annotations

from collections.abc import Generator

import pytest
from playwright.sync_api import expect

from tests.e2e.editorial_helpers import create_isolated_modes_db

# The default 5 s is short for a loaded machine: an import runs a check, reloads the lists, then
# opens the draft (#344). A passing check still returns at once.
expect.set_options(timeout=20_000)


@pytest.fixture
def isolated_modes_e2e_db() -> Generator[str, None, None]:
    """Yield a blank migrated temporary database for multi-mode E2E tests."""
    with create_isolated_modes_db() as tmp_url:
        yield tmp_url
