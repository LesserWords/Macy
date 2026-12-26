"""Decide whether a push to `dev` needs the heavy CI jobs (`test`, `stack-smoke`).

A push to `dev` is nearly always a merge commit of a green, up-to-date PR. Then the pushed
tree equals the tree of the PR head, and those jobs already passed on it. Any doubt: full run.
It prints `full=false` or `full=true` on stdout and the reason on stderr. It always exits 0.

Usage: python3 scripts/ci_push_gate.py >> "$GITHUB_OUTPUT"
"""

from __future__ import annotations

import json
import os
import subprocess
import sys

SKIPPED_JOBS: tuple[str, ...] = ("test", "stack-smoke")


def _run(*argv: str) -> str:
    return subprocess.run(  # noqa: S603 - fixed argv; only the CI environment fills it
        list(argv),
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=30,
    ).stdout


def _skip_reason() -> str:
    """Return why the heavy jobs may be skipped; raise `ValueError` with the reason if not."""
    event, ref = os.environ.get("GITHUB_EVENT_NAME"), os.environ.get("GITHUB_REF")
    if (event, ref) != ("push", "refs/heads/dev"):
        raise ValueError("not a push to dev")
    sha, repo = os.environ["GITHUB_SHA"], os.environ["GITHUB_REPOSITORY"]
    tree, parent_tree, parent = _run(
        "git", "rev-parse", f"{sha}^{{tree}}", f"{sha}^2^{{tree}}", f"{sha}^2"
    ).split()
    if tree != parent_tree:
        raise ValueError(f"tree differs from second parent {parent}")
    answer = _run("gh", "api", f"repos/{repo}/commits/{parent}/check-runs?per_page=100")
    body = json.loads(answer)
    if body["total_count"] != len(body["check_runs"]):
        raise ValueError(f"more than one page of check runs on {parent}")
    conclusions: dict[str, set[str | None]] = {}
    for run in body["check_runs"]:
        if run["app"]["slug"] == "github-actions":
            conclusions.setdefault(run["name"], set()).add(run["conclusion"])
    # At least one success, and no failed, cancelled or unfinished run of the same job.
    missing = [
        job
        for job in SKIPPED_JOBS
        if "success" not in conclusions.get(job, set())
        or not conclusions[job] <= {"success", "skipped"}
    ]
    if missing:
        raise ValueError(f"no green {', '.join(missing)} on {parent}")
    return f"Tree equals {parent}, where {' and '.join(SKIPPED_JOBS)} passed: heavy jobs skipped."


def main() -> int:
    try:
        reason, full = _skip_reason(), "false"
    except Exception as error:
        # Any doubt or error means a full run; a cost gate must never fail CI.
        reason, full = f"Full run: {error!r}", "true"
    print(f"full={full}")
    print(reason, file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
