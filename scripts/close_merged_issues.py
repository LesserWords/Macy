"""Close the issues a PR merged into `dev` names with `Closes #n` (runbook §6.1).

GitHub closes them only on a merge into `main`. The PR body is untrusted text: only issue
numbers are taken from it, and no part of it goes into a command.

Usage: uv run python scripts/close_merged_issues.py <pr number>
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from typing import Any

# Quoted or hidden text (template comments, code examples) closes nothing, as on GitHub.
QUOTED = re.compile(r"<!--.*?(?:-->|\Z)|(```|~~~).*?(?:\1|\Z)|`[^`\n]*`", re.DOTALL)
CLOSES = re.compile(r"\bclose[sd]?:?[ \t]+#(\d+)\b", re.IGNORECASE)


def closing_numbers(body: str) -> list[int]:
    """Issue numbers of this repository that the body closes, each once, in order."""
    found = CLOSES.findall(QUOTED.sub(" ", body))
    return list(dict.fromkeys(int(number) for number in found))


def _gh(*args: str) -> str:
    return subprocess.run(  # noqa: S603 - fixed argv; only integers come from the PR body
        ["gh", *args],  # noqa: S607
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
    ).stdout


def _view(kind: str, number: int, fields: str) -> dict[str, Any]:
    data: dict[str, Any] = json.loads(_gh(kind, "view", str(number), "--json", fields))
    return data


def _close(number: int, pr: int) -> None:
    issue = _view("issue", number, "state,url")
    if issue["state"] == "OPEN" and "/issues/" in issue["url"]:
        _gh("issue", "close", str(number), "--comment", f"Fixed in #{pr} on dev.")
        print(f"Closed #{number}.")
    else:
        print(f"Skipped #{number}: not an open issue.")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Close the issues a merged PR names.")
    parser.add_argument("pr", type=int)
    pr = parser.parse_args(argv).pr
    data = _view("pr", pr, "state,baseRefName,body")
    if data["state"] != "MERGED" or data["baseRefName"] != "dev":
        print(f"#{pr} is not merged into dev: nothing closed.", file=sys.stderr)
        return 1
    failed = 0
    for number in closing_numbers(data["body"] or ""):
        try:
            _close(number, pr)
        except subprocess.CalledProcessError as exc:
            print(f"#{number} not closed: {exc.stderr}", file=sys.stderr)
            failed = 1
    return failed


if __name__ == "__main__":
    sys.exit(main())
