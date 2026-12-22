"""Tests that run git cannot reach a repository named by GIT_DIR (2026-12-21 retro)."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _clean_env() -> dict[str, str]:
    return {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}


def _decoy_repo(path: Path) -> Path:
    subprocess.run(  # noqa: S603 - fixed argv, test-only
        ["git", "init", "-q", str(path)],  # noqa: S607
        check=True,
        env=_clean_env(),
    )
    return path / ".git"


def test_git_tests_leave_an_exported_repository_alone(tmp_path: Path) -> None:
    git_dir = _decoy_repo(tmp_path / "decoy")
    before = (git_dir / "config").read_bytes()
    env = _clean_env() | {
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
