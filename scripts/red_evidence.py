"""Red-commit evidence check (H2-06, ADR-043).

A PR that adds or changes test files must hold a `test(red):` commit. The new or changed
tests in that commit must fail when run at that commit. Squash-merge hides this history,
so CI checks it on the PR branch before merge.

A red test must fail on an assertion (#212). A failure on a stub that raises, or on a
missing module, name, table or route, is no evidence: the check names the test and type.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

RED_SUBJECT = re.compile(r"^test\(red\):")
EXEMPT_TRAILER = re.compile(r"^Red-Evidence: not-applicable \(.+\)$", re.MULTILINE)
TEST_FILE = re.compile(r"(^|/)test_[^/]*\.py$")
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


def _git(repo: str, *args: str) -> str:
    return subprocess.run(  # noqa: S603 - fixed argv
        ["git", "-C", repo, *args],  # noqa: S607
        check=True,
        capture_output=True,
        text=True,
    ).stdout


def _test_files(repo: str, *rev_args: str) -> list[str]:
    names = _git(repo, "diff", "--name-only", "--diff-filter=AM", *rev_args).splitlines()
    return [name for name in names if TEST_FILE.search(name)]


def _run_red_tests(repo: str, sha: str, files: list[str]) -> tuple[bool, list[str]]:
    """Run the red tests at `sha`: (some failed, failures that are no evidence)."""
    with tempfile.TemporaryDirectory() as tmp:
        tree = str(Path(tmp) / "red")
        (Path(tmp) / "_red_probe.py").write_text(PROBE, encoding="utf-8")
        report = Path(tmp) / "failures.jsonl"
        report.touch()
        env = {
            **os.environ,
            "RED_PROBE_OUT": str(report),
            "PYTHONPATH": os.pathsep.join(filter(None, [tmp, os.environ.get("PYTHONPATH")])),
        }
        _git(repo, "worktree", "add", "-q", "--detach", tree, sha)
        try:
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
        finally:
            _git(repo, "worktree", "remove", "--force", tree)
        rows = [json.loads(line) for line in report.read_text(encoding="utf-8").splitlines()]
    bad = [f"{node} ({names[0]})" for node, names in rows if NOT_EVIDENCE.intersection(names)]
    return result.returncode == PYTEST_FAILED, bad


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
