"""Red-commit evidence check (H2-06, ADR-043).

A PR that adds or changes test files must hold a `test(red):` commit. The new or changed
tests in that commit must fail when run at that commit. Squash-merge hides this history,
so CI checks it on the PR branch before merge.
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
import tempfile
from pathlib import Path

RED_SUBJECT = re.compile(r"^test\(red\):")
EXEMPT_TRAILER = re.compile(r"^Red-Evidence: not-applicable \(.+\)$", re.MULTILINE)
TEST_FILE = re.compile(r"(^|/)test_[^/]*\.py$")
PYTEST_FAILED = 1  # pytest exit code: tests ran and some failed (not usage or collection error)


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


def _red_tests_fail(repo: str, sha: str, files: list[str]) -> bool:
    with tempfile.TemporaryDirectory() as tmp:
        tree = str(Path(tmp) / "red")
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
                    *files,
                ],
                cwd=tree,
                check=False,
            )
        finally:
            _git(repo, "worktree", "remove", "--force", tree)
    return result.returncode == PYTEST_FAILED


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
    for sha in reds:
        files = _test_files(repo, f"{sha}^", sha)
        if files and _red_tests_fail(repo, sha, files):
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
