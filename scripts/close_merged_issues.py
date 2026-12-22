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

# Quoted or hidden text (template comments, code examples) closes nothing, as on GitHub: comments,
# fences (also in lists and blockquotes), and code spans inside one paragraph. Accepted limits:
# indented code blocks, `<pre>` and link text are read as plain text, and a fence also ends at a
# closing line that is indented or quoted more than GitHub allows. A fence after two containers on
# one line (`- - ` or `- > `) is not seen.
QUOTED = re.compile(
    r"<!--.*?(?:-->|\Z)"
    # Fence: 1 is the opening run, 2 or 3 its character. `{2,}+` is possessive: no backtracking.
    r"|^[ \t>]*(?:(?:[-*+]|[0-9]{1,9}[.)])[ \t]+)?((`)\2{2,}+(?=[^`\n]*\n)|(~)\3{2,}+)[^\n]*\n"
    r".*?(?:^[ \t>]*\1\2*\3*[ \t]*\r?$|\Z)"
    r"|(?<!`)(`+)(?!`)(?:(?!\n[ \t\r]*\n).)*?(?<!`)\4(?!`)",
    re.DOTALL | re.MULTILINE,
)
# ASCII digits, at most nine: `int` refuses very long numbers, and no issue is `#0`.
CLOSES = re.compile(r"\bclose[sd]?:?[ \t]+#([1-9][0-9]{0,8})\b", re.IGNORECASE)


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
    try:
        data = _view("pr", pr, "state,baseRefName,body")
    except subprocess.CalledProcessError as exc:
        print(f"#{pr} not read, nothing closed: {exc.stderr}", file=sys.stderr)
        return 1
    if data["state"] != "MERGED" or data["baseRefName"] != "dev":
        print(f"#{pr} is not merged into dev: nothing closed.", file=sys.stderr)
        return 1
    numbers = closing_numbers(data["body"] or "")
    if not numbers:
        print(f"#{pr} names no issue to close.")
    failed = 0
    for number in numbers:
        try:
            _close(number, pr)
        except subprocess.CalledProcessError as exc:
            print(f"#{number} not closed: {exc.stderr}", file=sys.stderr)
            failed = 1
    return failed


if __name__ == "__main__":
    sys.exit(main())
