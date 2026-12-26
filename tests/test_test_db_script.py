"""Tests for scripts/test-db.sh (#241): a fake `docker` on PATH logs each call."""

from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path

import pytest

from tests.test_deploy_script import _sh_executable

TEST_DB_SH = Path(__file__).resolve().parent.parent / "scripts" / "test-db.sh"
COMPOSE = (
    r"compose -p macy-test-45441 -f .+/infra/compose\.yaml -f .+/infra/compose\.e2e\.yaml"
    r" -f .+/infra/compose\.test-db\.yaml"
)
ENV = r"\|45441\|macy_test"


def _run(*args: str, env: dict[str, str]) -> subprocess.CompletedProcess[str]:
    sh = _sh_executable()
    if not sh:
        pytest.skip("POSIX shell not available")
    return subprocess.run(  # noqa: S603
        [sh, str(TEST_DB_SH), *args], capture_output=True, text=True, env=env, check=False
    )


def _fake_docker(tmp_path: Path) -> tuple[dict[str, str], Path]:
    """Put a `docker` on PATH that logs `argv|E2E_DB_PORT|POSTGRES_DB` and prints noise."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    log = tmp_path / "docker.log"
    docker = bin_dir / "docker"
    docker.write_text(
        "#!/usr/bin/env sh\n"
        f'printf "%s|%s|%s\\n" "$*" "$E2E_DB_PORT" "$POSTGRES_DB" >> "{log.as_posix()}"\n'
        "echo docker-noise\n",
        encoding="utf-8",
    )
    docker.chmod(0o755)
    return {**os.environ, "PATH": os.pathsep.join([str(bin_dir), os.environ.get("PATH", "")])}, log


def test_refuses_dev_database_port(tmp_path: Path) -> None:
    env, log = _fake_docker(tmp_path)
    res = _run("--port", "5432", env=env)
    assert res.returncode == 2
    assert "refusing port 5432" in res.stderr
    assert not log.exists()


@pytest.mark.parametrize(
    "args",
    [
        (),
        ("--port",),
        ("--port", "abc"),
        ("--port", "45432", "up"),
        ("--port", "0"),
        ("--port", "045441"),
        ("--port", "70000"),
        ("--port", "99999999999999999999"),
    ],
)
def test_rejects_bad_arguments_with_usage(args: tuple[str, ...], tmp_path: Path) -> None:
    env, log = _fake_docker(tmp_path)
    res = _run(*args, env=env)
    assert res.returncode == 2
    assert "Usage: sh scripts/test-db.sh --port N [down]" in res.stderr
    assert not log.exists()


def test_up_migrates_the_port_project_and_prints_only_the_url(tmp_path: Path) -> None:
    env, log = _fake_docker(tmp_path)
    res = _run("--port", "45441", env=env)
    assert res.returncode == 0, res.stderr
    assert res.stdout == (
        'export TEST_DATABASE_URL="postgres://app:app_secret@127.0.0.1:45441/macy_test?sslmode=disable"\n'
    )
    assert "docker-noise" in res.stderr
    up, migrate = log.read_text(encoding="utf-8").splitlines()
    assert re.fullmatch(f"{COMPOSE} up -d --wait db{ENV}", up)
    assert re.fullmatch(f"{COMPOSE} run --rm --no-deps migrate up{ENV}", migrate)


def test_down_removes_the_project_and_its_volume(tmp_path: Path) -> None:
    env, log = _fake_docker(tmp_path)
    res = _run("--port", "45441", "down", env=env)
    assert res.returncode == 0, res.stderr
    assert res.stdout == ""
    (down,) = log.read_text(encoding="utf-8").splitlines()
    assert re.fullmatch(f"{COMPOSE} down -v{ENV}", down)
