"""H1-07 tests: docs, ADR tables, OpenSpec archive, and web CI match the repo (#38)."""

from __future__ import annotations

import re
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent


def _read(path: str) -> str:
    return (ROOT / path).read_text(encoding="utf-8")


def test_ci_runs_web_typecheck_and_tests() -> None:
    """Web CI: the SPA is type-checked and tested on every push and PR."""
    job = yaml.safe_load(_read(".github/workflows/ci.yml"))["jobs"]["web"]
    commands = "\n".join(str(step.get("run", "")) for step in job["steps"])
    for cmd in ("npm --prefix web ci", "npm --prefix web run typecheck", "npm --prefix web test"):
        assert cmd in commands


def test_adr_039_team_tier_counts_the_team_compose_services() -> None:
    """ADR-039 Tier 2 row names the real container count and the default-on remote MCP."""
    services = yaml.safe_load(_read("infra/compose.team.yaml"))["services"]
    row = next(
        line for line in _read_adr("ADR-039").splitlines() if "**Tier 2 — Turnkey Team**" in line
    )
    count = re.search(r"\| `(\d+)` \(", row)
    assert count is not None
    assert int(count.group(1)) == len(services)
    assert all(f"`{name}`" in row for name in services)
    assert "remote-mcp" in row


def test_adr_036_names_the_frontend_stack_in_use() -> None:
    """ADR-036 chosen option lists the packages `web/package.json` uses (Tailwind, no shadcn)."""
    chosen = next(line for line in _read_adr("ADR-036").splitlines() if "(chosen)" in line)
    assert "Tailwind CSS" in chosen
    assert "shadcn" not in chosen


@pytest.mark.parametrize(
    "change",
    ["2026-11-30-m12-theme-pool-and-research-depth", "2026-12-04-m15-02-web-home-and-ideas"],
)
def test_finished_openspec_changes_are_archived(change: str) -> None:
    """OpenSpec: merged M12 and M15-02 changes live under `changes/archive/`."""
    changes = ROOT / "openspec" / "changes"
    assert not (changes / change).exists()
    assert any((changes / "archive").glob(f"*{change.split('-', 3)[3]}"))


def test_m15_status_is_in_progress() -> None:
    """Plans: M15 shows the same status as the plans index (2/4 merged, paused for H1)."""
    assert "**Status:** In progress" in _read("docs/plans/M15.md")


def _read_adr(prefix: str) -> str:
    return next((ROOT / "docs" / "adr").glob(f"{prefix}-*.md")).read_text(encoding="utf-8")


def test_release_live_e2e_tests_the_staging_variable() -> None:
    """#215: a plain dispatch tests `vars.STAGING_APP_URL`, and step 4 names the deploy switch."""
    inputs = yaml.safe_load(_read(".github/workflows/e2e-live.yml"))["on"]["workflow_dispatch"]
    assert inputs["inputs"]["staging_url"]["default"] == ""
    release = _read("docs/runbook.md").split("**Cut a release:**", 1)[1]
    step4 = next(line for line in release.splitlines() if line.startswith("4. "))
    assert "STAGING_DEPLOY_ENABLED" in step4


_MD_LINK = re.compile(r"\]\((?!https?:|mailto:|#)([^)\s#]+)")
_CODE_SPAN = re.compile(r"`[^`]*`")


def test_archived_changes_have_no_broken_relative_links() -> None:
    """#219: `openspec archive` moves a change one folder deeper; its relative links must hold."""
    broken = [
        f"{md.relative_to(ROOT).as_posix()}: {target}"
        for md in sorted((ROOT / "openspec" / "changes" / "archive").rglob("*.md"))
        for target in _MD_LINK.findall(_CODE_SPAN.sub("", md.read_text(encoding="utf-8")))
        if not (md.parent / target).exists()
    ]
    assert broken == []
