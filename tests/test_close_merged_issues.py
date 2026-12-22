"""`scripts/close_merged_issues.py` closes issues after a merge into `dev` (2026-12-21 retro)."""

from __future__ import annotations

import json
import subprocess
from typing import Any

import pytest

from scripts import close_merged_issues

BODY = """## Title
Closes #12, closes #13. closes: #12
Part of #14 · other/repo: Closes other/repo#15
<!-- Closes #16 -->
`Closes #17` and ```
Closes #18
```
Closes #19$(touch pwned)
"""


def test_only_plain_closing_lines_name_issues() -> None:
    assert close_merged_issues.closing_numbers(BODY) == [12, 13, 19]


class FakeGh:
    """Answers `gh` calls from fixed data and records the writes."""

    def __init__(self, pr: dict[str, Any], issues: dict[int, dict[str, str]]) -> None:
        self.pr, self.issues = pr, issues
        self.closed: list[list[str]] = []

    def __call__(self, args: list[str], **_: Any) -> subprocess.CompletedProcess[str]:
        kind, verb, number = args[1:4]
        out = ""
        if verb == "view":
            data = self.pr if kind == "pr" else self.issues[int(number)]
            out = json.dumps(data)
        else:
            self.closed.append(args[1:])
        return subprocess.CompletedProcess(args, 0, out, "")


def _pr(**changes: str) -> dict[str, str]:
    return {
        "state": "MERGED",
        "baseRefName": "dev",
        "body": "Closes #1 Closes #2 Closes #3",
    } | changes


def test_merged_dev_pr_closes_its_open_issues(monkeypatch: pytest.MonkeyPatch) -> None:
    base = "https://github.com/o/r"
    gh = FakeGh(
        _pr(),
        {
            1: {"state": "OPEN", "url": f"{base}/issues/1"},
            2: {"state": "CLOSED", "url": f"{base}/issues/2"},
            3: {"state": "OPEN", "url": f"{base}/pull/3"},
        },
    )
    monkeypatch.setattr(subprocess, "run", gh)

    assert close_merged_issues.main(["40"]) == 0
    assert gh.closed == [["issue", "close", "1", "--comment", "Fixed in #40 on dev."]]


@pytest.mark.parametrize("changes", [{"state": "OPEN"}, {"baseRefName": "main"}])
def test_other_prs_close_nothing(monkeypatch: pytest.MonkeyPatch, changes: dict[str, str]) -> None:
    gh = FakeGh(_pr(**changes), {})
    monkeypatch.setattr(subprocess, "run", gh)

    assert close_merged_issues.main(["40"]) == 1
    assert gh.closed == []


def test_unknown_number_does_not_stop_the_rest(monkeypatch: pytest.MonkeyPatch) -> None:
    gh = FakeGh(
        _pr(body="Closes #9 Closes #1"),
        {1: {"state": "OPEN", "url": "https://github.com/o/r/issues/1"}},
    )

    def run(args: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        if args[1:4] == ["issue", "view", "9"]:
            raise subprocess.CalledProcessError(1, args, stderr="not found")
        return gh(args, **kwargs)

    monkeypatch.setattr(subprocess, "run", run)
    failure = None
    try:
        code = close_merged_issues.main(["40"])
    except subprocess.CalledProcessError as exc:
        failure, code = exc, None

    assert failure is None
    assert code == 1
    assert [args[2] for args in gh.closed] == ["1"]


@pytest.mark.parametrize(
    "body", ["~~~\nCloses #1\n~~~", "```\nCloses #1", "<!-- Closes #1", "closesd #1"]
)
def test_hidden_or_misspelt_lines_close_nothing(body: str) -> None:
    assert close_merged_issues.closing_numbers(body) == []
