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

from markdown_it import MarkdownIt

# ASCII digits, at most nine: `int` refuses very long numbers, and no issue is `#0`.
CLOSES = re.compile(r"\bclose[sd]?:?[ \t]+#([1-9][0-9]{0,8})\b", re.IGNORECASE)


def _numbers(text: str) -> list[int]:
    return list(dict.fromkeys(int(number) for number in CLOSES.findall(text)))


def closing_numbers(body: str) -> list[int]:
    """Issue numbers of this repository that the body closes, each once, in order.

    Comments, HTML blocks, code and link text do not count. Markup inside the phrase, as in
    `Closes **#1**`, is not read: close those by hand (runbook §6.1).
    """
    text, links = [], 0
    for block in MarkdownIt("commonmark").enable("table").parse(body):
        for token in block.children or [block]:
            links += (token.type == "link_open") - (token.type == "link_close")
            # "\0" keeps blocks, and the text around a code span, comment or link, apart.
            text.append(token.content if token.type == "text" and not links else "\0")
    return _numbers("".join(text))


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
    body = data["body"] or ""
    numbers = closing_numbers(body)
    if skipped := [f"#{n}" for n in _numbers(body) if n not in numbers]:
        print(f"Not closed, in quoted or hidden text: {', '.join(skipped)}.")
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
