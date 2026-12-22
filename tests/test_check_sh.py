"""`scripts/check.sh` refuses an exported git location (2026-12-21 retro)."""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


@pytest.mark.parametrize("name", ["GIT_DIR", "GIT_WORK_TREE"])
def test_gate_refuses_an_exported_git_location(tmp_path: Path, name: str) -> None:
    # Stub the gate's tools: a gate without the guard must not run for real here.
    for tool in ("uv", "npx", "git"):
        (tmp_path / tool).write_text("#!/bin/sh\nexit 0\n", encoding="utf-8", newline="\n")
        (tmp_path / tool).chmod(0o755)
    env = {**os.environ, "PATH": f"{tmp_path}{os.pathsep}{os.environ['PATH']}"}
    env[name] = str(tmp_path / "elsewhere")

    result = subprocess.run(  # noqa: S603 - fixed argv, test-only
        [shutil.which("sh") or "sh", "scripts/check.sh"],
        cwd=ROOT,
        env=env,
        check=False,
        capture_output=True,
        text=True,
    )

    assert result.returncode == 2
    assert f"unset {name}" in result.stderr
