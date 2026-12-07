"""M16-03 Red->Green tests: Streamlit and its separate sign-in are gone (#28)."""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ENGINE_SOURCES = sorted((ROOT / "engine").rglob("*.py"))


def _text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def test_streamlit_is_gone() -> None:
    assert not (ROOT / "app.py").exists()
    assert not (ROOT / ".streamlit").exists()
    for name in ("pyproject.toml", "uv.lock"):
        assert "streamlit" not in _text(ROOT / name).lower(), name
    compose = sorted((ROOT / "infra").glob("compose*.yaml"))
    offenders = [p.name for p in [*ENGINE_SOURCES, *compose] if "streamlit" in _text(p).lower()]
    assert offenders == []


def test_one_sign_in_service() -> None:
    assert not (ROOT / "engine" / "auth.py").exists()
    files = [
        *ENGINE_SOURCES,
        *(p for p in (ROOT / "infra").rglob("*") if p.is_file()),
        *(ROOT / "scripts").glob("*"),
        *ROOT.glob(".env*.example"),
    ]
    for legacy in ("oauth2callback", "AUTH_COOKIE_SECRET", "AUTH_REDIRECT_URI"):
        offenders = [p.name for p in files if p.is_file() and legacy in _text(p)]
        assert offenders == [], legacy
    stores = [p.name for p in ENGINE_SOURCES if "def check_local_rate_limit" in _text(p)]
    assert stores == ["passwords.py"]  # one login rate-limit store (exit review S3)


def test_every_streamlit_page_has_a_studio_home() -> None:
    plan = _text(ROOT / "docs" / "plans" / "M16.md")
    table = plan.split("## Streamlit → Studio Parity", 1)[1].split("\n\n", 2)[1]
    rows = [line for line in table.splitlines() if line.startswith("| ") and "---" not in line]
    status = {cells[0]: cells[2] for cells in (re.split(r"\s*\|\s*", r.strip("| ")) for r in rows)}
    status.pop("Streamlit page (`app.py`)")
    assert len(status) == 12
    assert [page for page, state in status.items() if not state.startswith("Done")] == []
