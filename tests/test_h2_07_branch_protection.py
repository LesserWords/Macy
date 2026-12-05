"""H2-07 tests: the runbook's required checks match the CI jobs (#43)."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parent.parent
RUNBOOK = (ROOT / "docs" / "runbook.md").read_text(encoding="utf-8")


def _section() -> str:
    match = re.search(r"^## Branch Protection \(`H2-07`\)\n(.*?)(?=^## )", RUNBOOK, re.S | re.M)
    assert match, "runbook has no Branch Protection (`H2-07`) section"
    return match.group(1)


def _payload() -> Any:
    match = re.search(r"```json\n(.*?)```", _section(), re.S)
    assert match, "branch-protection section has no JSON payload"
    return json.loads(match.group(1))


def test_required_checks_match_ci_jobs() -> None:
    """Every CI job is a required check, and every required check is a CI job."""
    jobs = set(yaml.safe_load((ROOT / ".github/workflows/ci.yml").read_text("utf-8"))["jobs"])
    checks = {c["context"] for c in _payload()["required_status_checks"]["checks"]}
    assert checks == jobs


def test_protection_needs_review_and_blocks_force_push_and_deletion() -> None:
    """Protection: 1 review, no force-push, no deletion, strict status checks."""
    payload = _payload()
    assert payload["required_pull_request_reviews"]["required_approving_review_count"] == 1
    assert payload["allow_force_pushes"] is False
    assert payload["allow_deletions"] is False
    assert payload["required_status_checks"]["strict"] is True


def test_runbook_gives_commands_for_dev_and_main() -> None:
    """The owner runs one `gh api` command per protected branch."""
    section = _section()
    for branch in ("dev", "main"):
        assert f"repos/LesserWords/Macy/branches/{branch}/protection" in section
