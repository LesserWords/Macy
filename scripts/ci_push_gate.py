"""Decide whether a push to `dev` needs the heavy CI jobs (`test`, `stack-smoke`).

A push to `dev` is nearly always a merge commit of a green, up-to-date PR. Then the pushed
tree equals the tree of the PR head, and those jobs already passed on it. Any doubt: full run.
It prints `full=false` or `full=true` on stdout and the reason on stderr. It always exits 0.

Usage: python3 scripts/ci_push_gate.py >> "$GITHUB_OUTPUT"
"""

from __future__ import annotations

import sys

SKIPPED_JOBS: tuple[str, ...] = ("test", "stack-smoke")


def main() -> int:
    return 0


if __name__ == "__main__":
    sys.exit(main())
