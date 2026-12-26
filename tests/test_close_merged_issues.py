"""`scripts/close_merged_issues.py` closes issues after a merge into `dev` (2026-12-21 retro)."""

from __future__ import annotations

import contextlib
import json
import subprocess
import time
from typing import Any

import pytest

from scripts import close_merged_issues

BODY = """## Title
Closes #12, closes #13. closes: #12
Part of #14 · other/repo: Closes other/repo#15
<!-- Closes #16 -->
`Closes #17` and
```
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


@pytest.mark.parametrize(
    "body",
    [
        "````md\n```\nCloses #1\n```\n````",
        "~~~~\r\n~~~\r\nCloses #1\r\n~~~\r\n~~~~",
        "``Closes #1``",
        "`` a ` Closes #1 ``",
        "`a\nCloses #1`",
        "- a\n  - b\n    ```sh\n    x\n\n    Closes #1\n    ```\n",
        "1. ```\n   a\n\n   Closes #1\n   ```",
        "> ~~~\n> Closes #1\n> ~~~",
        "```\n```~\nCloses #1\n```",
        "Use a ` char:\n```sh\necho `date`\nCloses #1\n```",
        "> ```\n> a\n\n```\nCloses #1\n```",
        "- - ```\n    Closes #1\n    ```",
        "<pre>\nCloses #1\n</pre>",
        "Closes `foo` #1",
        "[Closes #1](https://github.com/o/r/issues/1)",
        "Closes #0",
        "Closes #\u0661\u0662",
        "Closes #" + "9" * 5000,
    ],
    ids=[
        "nested",
        "nested-crlf",
        "double",
        "inner",
        "newline",
        "deep-list",
        "numbered-list",
        "blockquote",
        "mixed-closer",
        "stray-tick-before-fence",
        "fence-after-open-quote",
        "two-containers",
        "pre",
        "span-between",
        "link-text",
        "zero",
        "non-ascii",
        "huge",
    ],
)
def test_quoted_or_impossible_numbers_close_nothing(body: str) -> None:
    found: list[int] | None = None
    with contextlib.suppress(ValueError):
        found = close_merged_issues.closing_numbers(body)

    assert found == []


@pytest.mark.parametrize(
    "body",
    [
        "a ` b\n\nCloses #1\n\nc ` d",
        "a ` b\r\n\r\nCloses #1\r\n\r\nc ` d",
        "```x``` is inline\nCloses #1",
        "```\ncode\n```\nCloses #1",
        "- ```\n  a\n\n  b\n  ```\nCloses #1",
        "~~~\ncode\n~~~~~\nCloses #1",
        "- a ` b\n- Closes #1\n- c ` d",
        "a \\` b Closes #1 c \\` d",
        "> ```\n> a\n\nCloses #1",
        "Uses <!-- as marker.\n\nCloses #1",
        "**Closes #1**",
        "| a |\n|---|\n| Closes #1 |",
    ],
    ids=[
        "stray-ticks",
        "stray-ticks-crlf",
        "inline-at-line-start",
        "after-fence",
        "after-list-fence",
        "after-longer-closer",
        "stray-ticks-in-list",
        "escaped-ticks",
        "after-open-quoted-fence",
        "comment-marker-in-text",
        "bold",
        "table",
    ],
)
def test_text_outside_quotes_still_closes(body: str) -> None:
    assert close_merged_issues.closing_numbers(body) == [1]


@pytest.mark.parametrize(
    "unit",
    [
        "<!--",
        "```\n",
        "~~~\n",
        "~",
        "`",
        " ",
        "> ",
        "- ",
        "` ",
        "`\n\n",
        "close: ",
        "Closes #",
        "close" + " " * 500,
    ],
)
def test_long_bodies_are_read_quickly(unit: str) -> None:
    # GitHub caps a PR body at 65,536 characters; backtick runs of unequal length never pair.
    runs = "".join("`" * size + "a" for size in range(1, 361))
    for body in ((unit * 65_000)[:65_000], runs, "a".join(["`" * 2, unit * 100]) + runs):
        started = time.perf_counter()
        close_merged_issues.closing_numbers(body)
        assert time.perf_counter() - started < 10  # loose for loaded CI runners


def test_failed_pr_view_shows_the_gh_message(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def run(args: list[str], **_: Any) -> subprocess.CompletedProcess[str]:
        raise subprocess.CalledProcessError(1, args, stderr="no pull request found")

    monkeypatch.setattr(subprocess, "run", run)
    code = None
    with contextlib.suppress(subprocess.CalledProcessError):
        code = close_merged_issues.main(["40"])

    assert code == 1
    assert "no pull request found" in capsys.readouterr().err


def test_body_without_an_issue_says_so(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(subprocess, "run", FakeGh(_pr(body="Part of #1"), {}))

    assert close_merged_issues.main(["40"]) == 0
    assert capsys.readouterr().out == "#40 names no issue to close.\n"


def test_skipped_numbers_are_named(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(subprocess, "run", FakeGh(_pr(body="`Closes #1`"), {}))

    assert close_merged_issues.main(["40"]) == 0
    assert "Not closed, in quoted or hidden text: #1." in capsys.readouterr().out
