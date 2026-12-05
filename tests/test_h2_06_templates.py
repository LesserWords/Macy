"""H2-06 tests: threat-model step, milestone exit review, and red-commit evidence (#43)."""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

import pytest

from scripts import red_evidence

ROOT = Path(__file__).resolve().parent.parent
PLANS = ROOT / "docs" / "plans"
PASSING = "def test_ok():\n    assert True\n"
FAILING = "def test_ok():\n    assert False\n"


@pytest.mark.parametrize("path", [".github/pull_request_template.md", "docs/templates/pr-plan.md"])
def test_pr_templates_have_threat_model_section(path: str) -> None:
    text = (ROOT / path).read_text(encoding="utf-8")
    assert re.search(r"^### Threat model / abuse cases", text, re.MULTILINE)
    assert "/security-review" in text


@pytest.mark.parametrize("plan", ["H1", "H2", "M15", "M16", "M17"])
def test_every_exit_gate_has_architecture_and_security_review(plan: str) -> None:
    text = (PLANS / f"{plan}.md").read_text(encoding="utf-8")
    gate = text.split(f"## {plan} Exit Gate", 1)[1]
    items = [line for line in gate.splitlines() if line.startswith("- [")]
    assert any("Architecture + security exit review" in line for line in items)


def _git(repo: Path, *args: str) -> None:
    subprocess.run(  # noqa: S603 - fixed argv, test-only
        ["git", "-c", "user.name=t", "-c", "user.email=t@t", *args],  # noqa: S607
        cwd=repo,
        check=True,
        capture_output=True,
    )


def _commit(repo: Path, message: str, files: dict[str, str]) -> None:
    for name, body in files.items():
        (repo / name).parent.mkdir(parents=True, exist_ok=True)
        (repo / name).write_text(body, encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", message)


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    _git(tmp_path, "init", "-q", "-b", "base")
    _commit(tmp_path, "chore: base", {"README.md": "base\n"})
    _git(tmp_path, "checkout", "-q", "-b", "pr")
    return tmp_path


def _run(repo: Path) -> int:
    return red_evidence.main(["--base", "base", "--repo", str(repo)])


def test_red_commit_with_failing_new_tests_passes(repo: Path) -> None:
    _commit(repo, "test(red): add check (#1)", {"tests/test_new.py": FAILING})
    _commit(repo, "feat: make it pass (#1)", {"tests/test_new.py": PASSING})
    assert _run(repo) == 0


def test_missing_red_commit_fails(repo: Path) -> None:
    _commit(repo, "feat: add check and code (#1)", {"tests/test_new.py": PASSING})
    assert _run(repo) == 1


def test_red_commit_whose_tests_pass_fails(repo: Path) -> None:
    _commit(repo, "test(red): add check (#1)", {"tests/test_new.py": PASSING})
    assert _run(repo) == 1


def test_pr_without_test_changes_needs_no_red_commit(repo: Path) -> None:
    _commit(repo, "docs: wording (#1)", {"docs/x.md": "x\n"})
    assert _run(repo) == 0


def test_trailer_exempts_refactor_prs(repo: Path) -> None:
    message = "refactor: rename helper (#1)\n\nRed-Evidence: not-applicable (rename only)"
    _commit(repo, message, {"tests/test_new.py": PASSING})
    assert _run(repo) == 0
