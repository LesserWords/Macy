"""M16-03 Red->Green tests: guides describe Studio only and follow the guide template (#28)."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
GUIDES = [
    "README.md",
    "docs/guides/user-guide.md",
    "docs/guides/developer-guide.md",
    "docs/guides/environment-and-credentials.md",
    "docs/runbook.md",
    "docs/features/F22-pocket-and-modular-capabilities.md",
]
TEMPLATED = ["docs/guides/user-guide.md", "docs/guides/developer-guide.md", "docs/runbook.md"]
LEGACY = re.compile(
    r"streamlit|_stcore|:8501|\b8501\b|\bapp\.py\b|AUTH_COOKIE_SECRET|AUTH_REDIRECT_URI|"
    r"oauth2callback|/studio/|check_translations|secrets\.toml|AUTH_MODE",
    re.IGNORECASE,
)


@pytest.mark.parametrize("path", GUIDES)
def test_guide_describes_studio_only(path: str) -> None:
    text = (ROOT / path).read_text(encoding="utf-8")
    assert LEGACY.findall(text) == []


@pytest.mark.parametrize("path", TEMPLATED)
def test_guide_follows_the_template(path: str) -> None:
    text = (ROOT / path).read_text(encoding="utf-8")
    head = "\n".join(text.splitlines()[:12])
    assert "> **Reference:**" in head
    assert "## Quick Summary" in text
    assert "```mermaid" in text
    assert re.search(r"^\| *(Symptom|Message / Symptom)", text, re.MULTILINE)


def test_adr_014_is_superseded_by_adr_036() -> None:
    adr = (ROOT / "docs/adr/ADR-014-admin-ui-and-services.md").read_text(encoding="utf-8")
    assert "**Status:** Superseded by [ADR-036]" in adr
    index = (ROOT / "docs/adr/README.md").read_text(encoding="utf-8")
    row = next(line for line in index.splitlines() if "[014]" in line)
    assert "Superseded by ADR-036" in row
