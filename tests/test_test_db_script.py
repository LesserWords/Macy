"""Tests for scripts/test-db.sh argument guards (#241); they never start Docker."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from tests.test_deploy_script import _sh_executable

TEST_DB_SH = Path(__file__).resolve().parent.parent / "scripts" / "test-db.sh"


def _run(*args: str) -> subprocess.CompletedProcess[str]:
    sh = _sh_executable()
    if not sh:
        pytest.skip("POSIX shell not available")
    return subprocess.run(  # noqa: S603
        [sh, str(TEST_DB_SH), *args], capture_output=True, text=True, check=False
    )


def test_refuses_dev_database_port() -> None:
    res = _run("--port", "5432")
    assert res.returncode == 2
    assert "refusing port 5432" in res.stderr


@pytest.mark.parametrize("args", [(), ("--port",), ("--port", "abc"), ("--port", "45432", "up")])
def test_rejects_bad_arguments_with_usage(args: tuple[str, ...]) -> None:
    res = _run(*args)
    assert res.returncode == 2
    assert "Usage: sh scripts/test-db.sh --port N [down]" in res.stderr
