"""`scripts/check.sh`: guards, stale web build, and the short way back after a failed test."""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent
FAILED_TEST = "tests/test_a.py::test_b"


def _run_gate(
    tmp_path: Path, *args: str, extra_env: dict[str, str] | None = None
) -> tuple[subprocess.CompletedProcess[str], list[str]]:
    """Run the gate of this checkout in a small tree with stub tools: (result, tool calls)."""
    tree, tools, log = tmp_path / "tree", tmp_path / "tools", tmp_path / "calls.log"
    shutil.copytree(
        ROOT / "scripts",
        tree / "scripts",
        ignore=shutil.ignore_patterns("*.py"),
        dirs_exist_ok=True,
    )
    if not (tree / "web").exists():
        _web_tree(tree / "web")
    tools.mkdir()
    for tool in ("uv", "npx", "git"):
        (tools / tool).write_text(
            f'#!/bin/sh\necho "{tool} $* telemetry=${{OPENSPEC_TELEMETRY-unset}}"'
            f' >> "{log.as_posix()}"\n',
            encoding="utf-8",
            newline="\n",
        )
        (tools / tool).chmod(0o755)
    drop = {"OPENSPEC_TELEMETRY", "DO_NOT_TRACK", "GIT_DIR", "GIT_WORK_TREE"}
    env = {k: v for k, v in os.environ.items() if k not in drop}
    env["PATH"] = f"{tools}{os.pathsep}{env['PATH']}"
    result = subprocess.run(  # noqa: S603 - fixed argv, test-only
        [shutil.which("sh") or "sh", "scripts/check.sh", *args],
        cwd=tree,
        env={**env, **(extra_env or {})},
        check=False,
        capture_output=True,
        text=True,
    )
    return result, log.read_text(encoding="utf-8").splitlines() if log.exists() else []


def _web_tree(web: Path) -> None:
    """A web client whose build is one hour newer than its sources."""
    (web / "src" / "pages").mkdir(parents=True)
    (web / "dist").mkdir()
    sources = ["package.json", "package-lock.json", "tsconfig.json", "vite.config.ts"]
    for name in ["src/pages/Home.tsx", "index.html", *sources, "dist/index.html"]:
        (web / name).write_text("x", encoding="utf-8")
    for path in [web / "src", *web.rglob("*")]:
        os.utime(path, (1_700_000_000, 1_700_000_000))
    os.utime(web / "dist" / "index.html", (1_700_003_600, 1_700_003_600))


def _last_failed(tmp_path: Path, content: str) -> None:
    """The file where pytest keeps the tests that failed and did not pass since."""
    cache = tmp_path / "tree/.pytest_cache/v/cache"
    cache.mkdir(parents=True)
    (cache / "lastfailed").write_text(content, encoding="utf-8")


def _pytest_calls(calls: list[str]) -> list[str]:
    return [call.partition(" telemetry=")[0] for call in calls if "uv run pytest" in call]


@pytest.mark.parametrize("name", ["GIT_DIR", "GIT_WORK_TREE"])
def test_gate_refuses_an_exported_git_location(tmp_path: Path, name: str) -> None:
    result, calls = _run_gate(tmp_path, extra_env={name: str(tmp_path / "elsewhere")})

    assert result.returncode == 2
    assert f"unset {name}" in result.stderr
    assert calls == []


def test_openspec_telemetry_off(tmp_path: Path) -> None:
    result, calls = _run_gate(tmp_path)

    assert result.returncode == 0, result.stderr
    openspec = [call for call in calls if "openspec" in call]
    assert [call.rpartition("telemetry=")[2] for call in openspec] == ["0"]
    workflow = yaml.safe_load((ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8"))
    job = workflow["jobs"]["openspec-validate"]
    assert job.get("env", {}).get("OPENSPEC_TELEMETRY") == "0"


@pytest.mark.parametrize("change", ["edited", "new", "deleted", "lockfile", "no build"])
def test_stale_web_build_stops_the_gate_before_any_check(tmp_path: Path, change: str) -> None:
    web = tmp_path / "tree" / "web"
    _web_tree(web)
    if change == "edited":
        os.utime(web / "src/pages/Home.tsx", (1_700_007_200, 1_700_007_200))
    elif change == "new":
        (web / "src/pages/New.tsx").write_text("x", encoding="utf-8")
    elif change == "deleted":
        (web / "src/pages/Home.tsx").unlink()
    elif change == "lockfile":
        os.utime(web / "package-lock.json", (1_700_007_200, 1_700_007_200))
    else:
        (web / "dist/index.html").unlink()

    result, calls = _run_gate(tmp_path)

    assert result.returncode == 2
    assert "npm --prefix web run build" in result.stderr
    assert calls == []


def test_ci_checks_the_web_build_before_the_tests() -> None:
    workflow = yaml.safe_load((ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8"))
    runs = [step.get("run", "") for step in workflow["jobs"]["test"]["steps"]]
    steps = [run for run in runs if "check_web_build.sh" in run or run.startswith("uv run pytest")]
    assert len(steps) == 2
    assert "npm --prefix web run build\nsh scripts/check_web_build.sh" in steps[0]


def test_full_gate_runs_the_whole_suite_in_parallel(tmp_path: Path) -> None:
    result, calls = _run_gate(tmp_path)

    assert result.returncode == 0, result.stderr
    assert _pytest_calls(calls) == ["uv run pytest -n auto --dist worksteal"]
    workflow = yaml.safe_load((ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8"))
    runs = [step.get("run") for step in workflow["jobs"]["test"]["steps"]]
    assert "uv run pytest -n auto --dist worksteal" in runs


def test_after_tests_reruns_only_the_named_tests_and_every_other_step(tmp_path: Path) -> None:
    (tmp_path / "full").mkdir()
    (tmp_path / "short").mkdir()
    _, full = _run_gate(tmp_path / "full")
    _last_failed(tmp_path / "short", "{}")
    result, short = _run_gate(tmp_path / "short", "--after-tests", FAILED_TEST)

    assert result.returncode == 0, result.stderr
    assert _pytest_calls(short) == [f"uv run pytest -n 1 --cov-append {FAILED_TEST}"]
    other = [call for call in full if "uv run pytest" not in call]
    assert [call for call in short if "uv run pytest" not in call] == other
    assert any("diff-cover" in call for call in other)


def test_after_tests_stops_while_a_failed_test_has_not_passed(tmp_path: Path) -> None:
    _last_failed(tmp_path, f'{{\n  "{FAILED_TEST}": true\n}}')

    result, calls = _run_gate(tmp_path, "--after-tests", "tests/test_other.py")

    assert result.returncode == 1
    assert FAILED_TEST in result.stderr
    assert not any("diff-cover" in call for call in calls)


@pytest.mark.parametrize(
    "args",
    [("--after-tests",), ("--after-tests", "--collect-only"), ("--after-test", FAILED_TEST)],
)
def test_gate_refuses_wrong_arguments(tmp_path: Path, args: tuple[str, ...]) -> None:
    result, calls = _run_gate(tmp_path, *args)

    assert result.returncode == 2
    assert calls == []
