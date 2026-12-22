"""Tests that run git cannot reach a repository named by GIT_DIR (2026-12-21 retro)."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

from scripts import red_evidence
from tests.gitenv import without_git_env

ROOT = Path(__file__).resolve().parent.parent


def _decoy_repo(path: Path) -> Path:
    subprocess.run(  # noqa: S603 - fixed argv, test-only
        ["git", "init", "-q", str(path)],  # noqa: S607
        check=True,
        env=without_git_env(),
    )
    return path / ".git"


def test_git_tests_leave_an_exported_repository_alone(tmp_path: Path) -> None:
    git_dir = _decoy_repo(tmp_path / "decoy")
    before = (git_dir / "config").read_bytes()
    env = without_git_env() | {
        "GIT_DIR": str(git_dir),
        "GIT_WORK_TREE": str(git_dir.parent),
        "GIT_INDEX_FILE": str(git_dir / "index"),
    }
    result = subprocess.run(  # noqa: S603 - fixed argv, test-only
        [
            sys.executable,
            "-m",
            "pytest",
            "-q",
            "--no-cov",
            "-p",
            "no:cacheprovider",
            "tests/test_h2_06_templates.py::test_red_commit_with_failing_new_tests_passes",
            "tests/test_oss_hygiene.py::test_oss_hygiene_git_history_audit",
        ],
        cwd=ROOT,
        env=env,
        check=False,
        capture_output=True,
        text=True,
    )
    assert (git_dir / "config").read_bytes() == before
    assert result.returncode == 0, result.stdout[-2000:]


def test_red_evidence_test_run_gets_no_git_location(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """An older red commit has no such fixture, so the runner drops the variables itself."""
    (tmp_path / "test_probe.py").write_text(
        "import os\n\n\ndef test_probe():\n    assert 'GIT_DIR' not in os.environ\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("GIT_DIR", str(tmp_path / "elsewhere"))
    failed, _ = red_evidence._run_pytest(tmp_path, str(tmp_path), ["test_probe.py"])
    assert not failed
