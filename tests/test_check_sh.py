"""`scripts/check.sh` guards: no exported git location, no OpenSpec telemetry."""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

import pytest
import yaml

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


def test_openspec_telemetry_off(tmp_path: Path) -> None:
    log = tmp_path / "telemetry.log"
    for tool in ("uv", "git"):
        (tmp_path / tool).write_text("#!/bin/sh\nexit 0\n", encoding="utf-8", newline="\n")
    (tmp_path / "npx").write_text(
        '#!/bin/sh\ncase "$*" in *openspec*) echo "${OPENSPEC_TELEMETRY-unset}" >>'
        f' "{log.as_posix()}";; esac\n',
        encoding="utf-8",
        newline="\n",
    )
    for tool in ("uv", "git", "npx"):
        (tmp_path / tool).chmod(0o755)
    drop = {"OPENSPEC_TELEMETRY", "DO_NOT_TRACK", "GIT_DIR", "GIT_WORK_TREE"}
    env = {k: v for k, v in os.environ.items() if k not in drop}
    env["PATH"] = f"{tmp_path}{os.pathsep}{env['PATH']}"

    result = subprocess.run(  # noqa: S603 - fixed argv, test-only
        [shutil.which("sh") or "sh", "scripts/check.sh"],
        cwd=ROOT,
        env=env,
        check=False,
        capture_output=True,
        text=True,
    )

    assert result.returncode == 0, result.stderr
    assert log.read_text(encoding="utf-8").split() == ["0"]
    workflow = yaml.safe_load((ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8"))
    job = workflow["jobs"]["openspec-validate"]
    assert job.get("env", {}).get("OPENSPEC_TELEMETRY") == "0"
