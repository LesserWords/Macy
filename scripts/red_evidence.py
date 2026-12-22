"""Red-commit evidence check (H2-06, ADR-043).

A PR that adds or changes test files must hold a `test(red):` commit. The new or changed
tests in that commit must fail when run at that commit. Squash-merge hides this history,
so CI checks it on the PR branch before merge.

A red test must fail on an assertion (#212). A failure on a stub that raises, or on a
missing module, name, table or route, is no evidence: the check names the test and type.

Web tests under `web/` run too (#244): first `tsc --noEmit`, then Vitest. A TypeScript
error, a file that fails to load, a `TypeError`, `ReferenceError` or `SyntaxError` is no
evidence.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

RED_SUBJECT = re.compile(r"^test\(red\):")
EXEMPT_TRAILER = re.compile(r"^Red-Evidence: not-applicable \(.+\)$", re.MULTILINE)
TEST_FILE = re.compile(r"(^|/)test_[^/]*\.py$")
WEB_TEST_FILE = re.compile(r"^web/src/.+\.(test|spec)\.[cm]?[jt]sx?$")
WEB_NOT_EVIDENCE = {"TypeError", "ReferenceError", "SyntaxError"}
ERROR_NAME = re.compile(r"^(\w+)")
PYTEST_FAILED = 1  # pytest exit code: tests ran and some failed (not usage or collection error)
NOT_EVIDENCE = {
    "NotImplementedError",
    "ImportError",
    "AttributeError",
    "NameError",
    "UndefinedTable",
    "UndefinedColumn",
    "NoMatchFound",
}
# Loaded into the red pytest run with `-p`: writes each failing test and its exception MRO.
PROBE = """import json, os


def pytest_runtest_makereport(item, call):
    if call.excinfo is not None:
        names = [cls.__name__ for cls in call.excinfo.type.__mro__]
        with open(os.environ["RED_PROBE_OUT"], "a", encoding="utf-8") as out:
            out.write(json.dumps([item.nodeid, names]) + "\\n")
"""


GIT_LOCATION_VARS = ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE")


def _git(repo: str, *args: str) -> str:
    return subprocess.run(  # noqa: S603 - fixed argv
        ["git", "-C", repo, *args],  # noqa: S607
        check=True,
        capture_output=True,
        text=True,
    ).stdout


def _test_files(repo: str, *rev_args: str) -> list[str]:
    names = _git(repo, "diff", "--name-only", "--diff-filter=AM", *rev_args).splitlines()
    return [name for name in names if TEST_FILE.search(name) or WEB_TEST_FILE.match(name)]


def _run_pytest(tree: Path, tmp: str, files: list[str]) -> tuple[bool, list[str]]:
    """Run red pytest files: (some failed, failures that are no evidence)."""
    (Path(tmp) / "_red_probe.py").write_text(PROBE, encoding="utf-8")
    report = Path(tmp) / "failures.jsonl"
    report.touch()
    # An exported git location (a hook, a shell) would send the tests' git to the real repository.
    inherited = {k: v for k, v in os.environ.items() if k not in GIT_LOCATION_VARS}
    env = {
        **inherited,
        "RED_PROBE_OUT": str(report),
        "PYTHONPATH": os.pathsep.join(filter(None, [tmp, os.environ.get("PYTHONPATH")])),
    }
    result = subprocess.run(  # noqa: S603 - fixed argv
        [
            sys.executable,
            "-m",
            "pytest",
            "-q",
            "--no-cov",
            "-p",
            "no:cacheprovider",
            "-p",
            "_red_probe",
            *files,
        ],
        cwd=tree,
        env=env,
        check=False,
    )
    rows = [json.loads(line) for line in report.read_text(encoding="utf-8").splitlines()]
    bad = [f"{node} ({names[0]})" for node, names in rows if NOT_EVIDENCE.intersection(names)]
    return result.returncode == PYTEST_FAILED, bad


def _node(web: Path, tool: str, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(  # noqa: S603 - fixed argv
        [shutil.which(tool) or tool, *args],
        cwd=web,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )


def _vitest_verdict(report: dict[str, Any], files: list[str]) -> tuple[bool, list[str]]:
    failed, bad = False, []
    for suite in report["testResults"]:
        path = suite["name"].replace("\\", "/")
        name = next((f for f in files if path.endswith(f)), path)
        if not suite["assertionResults"]:
            bad.append(f"{name} (load error: {(suite['message'] or '?').splitlines()[0]})")
        for case in suite["assertionResults"]:
            if case["status"] != "failed":
                continue
            failed = True
            kind = ERROR_NAME.match("".join(case["failureMessages"][:1]))
            if kind and kind.group(1) in WEB_NOT_EVIDENCE:
                bad.append(f"{name} > {case['fullName']} ({kind.group(1)})")
    return failed, bad


def _run_vitest(tree: Path, files: list[str]) -> tuple[bool, list[str]]:
    """Typecheck and run red web files: (some failed, failures that are no evidence)."""
    web = tree / "web"
    if not (web / "node_modules").is_dir() and _node(web, "npm", "ci").returncode:
        return False, ["web (npm ci failed)"]
    types = _node(web, "npx", "--no-install", "tsc", "--noEmit")
    errors = [f"web/{line}" for line in types.stdout.splitlines() if "error TS" in line]
    if types.returncode:
        return False, errors or [f"web (tsc failed: {types.stderr.strip()[:200]})"]
    out = web / "red-vitest.json"
    names = [name.removeprefix("web/") for name in files]
    _node(
        web,
        "npx",
        "--no-install",
        "vitest",
        "run",
        "--reporter=json",
        f"--outputFile={out}",
        *names,
    )
    if not out.is_file():
        return False, ["web (vitest wrote no report)"]
    return _vitest_verdict(json.loads(out.read_text(encoding="utf-8")), files)


def _run_red_tests(repo: str, sha: str, files: list[str]) -> tuple[bool, list[str]]:
    """Run the red tests at `sha`: (some failed, failures that are no evidence)."""
    python = [name for name in files if TEST_FILE.search(name)]
    web = [name for name in files if WEB_TEST_FILE.match(name)]
    with tempfile.TemporaryDirectory() as tmp:
        tree = Path(tmp) / "red"
        _git(repo, "worktree", "add", "-q", "--detach", str(tree), sha)
        installed = Path(repo, "web", "node_modules").resolve()
        if installed.is_dir() and (tree / "web").is_dir():  # reuse; Python tests may need it too
            (tree / "web" / "node_modules").symlink_to(installed, target_is_directory=True)
        try:
            failed, bad = _run_pytest(tree, tmp, python) if python else (False, [])
            if web:
                web_failed, web_bad = _run_vitest(tree, web)
                failed, bad = failed or web_failed, bad + web_bad
        finally:
            _git(repo, "worktree", "remove", "--force", str(tree))
    return failed, bad


def check(repo: str, base: str) -> str | None:
    """Return why the PR lacks red evidence, or None when the evidence holds."""
    if not _test_files(repo, f"{base}...HEAD"):
        return None
    log = _git(repo, "log", "--format=%H%x00%B%x01", f"{base}..HEAD")
    commits = [entry.strip().split("\0", 1) for entry in log.split("\1") if entry.strip()]
    if any(EXEMPT_TRAILER.search(body) for _, body in commits):
        return None
    reds = [sha for sha, body in commits if RED_SUBJECT.match(body)]
    if not reds:
        return "PR changes tests but has no `test(red):` commit"
    failed = False
    for sha in reds:
        files = _test_files(repo, f"{sha}^", sha)
        if not files:
            continue
        some_failed, bad = _run_red_tests(repo, sha, files)
        if bad:
            return f"red commit {sha[:7]} fails on a stub or missing object: {', '.join(bad)}"
        failed = failed or some_failed
    if failed:
        return None
    return "no `test(red):` commit has new or changed tests that fail at that commit"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", required=True, help="Base ref of the PR, e.g. origin/dev.")
    parser.add_argument("--repo", default=".")
    args = parser.parse_args(argv)
    reason = check(args.repo, args.base)
    print(f"red-evidence: {reason or 'ok'}", file=sys.stderr if reason else sys.stdout)
    return 1 if reason else 0


if __name__ == "__main__":
    raise SystemExit(main())
