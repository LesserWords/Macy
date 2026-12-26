"""`scripts/ci_push_gate.py` lets a push to `dev` skip jobs already green on the PR head (#246)."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any

import pytest
import yaml

from scripts import ci_push_gate

ROOT = Path(__file__).resolve().parent.parent
SHA = "a" * 40
PARENT = "b" * 40
TREE = "c" * 40
OTHER_TREE = "d" * 40

GREEN: list[dict[str, Any]] = [
    {"name": "check", "conclusion": "success", "app": {"slug": "github-actions"}},
    {"name": "test", "conclusion": "skipped", "app": {"slug": "github-actions"}},
    {"name": "test", "conclusion": "success", "app": {"slug": "github-actions"}},
    {"name": "stack-smoke", "conclusion": "success", "app": {"slug": "github-actions"}},
]


class FakeRun:
    """Answers `git` and `gh` calls from fixed data and records every argv."""

    def __init__(self, git: Any = None, gh: Any = None) -> None:
        self.git = git if git is not None else f"{TREE}\n{TREE}\n{PARENT}\n"
        self.gh = (
            gh if gh is not None else json.dumps({"total_count": len(GREEN), "check_runs": GREEN})
        )
        self.calls: list[list[str]] = []

    def __call__(self, args: list[str], **_: Any) -> subprocess.CompletedProcess[str]:
        self.calls.append(args)
        answer = self.git if args[0] == "git" else self.gh
        if isinstance(answer, BaseException):
            raise answer
        return subprocess.CompletedProcess(args, 0, answer, "")

    def tools(self) -> list[str]:
        return [call[0] for call in self.calls]


def _env(monkeypatch: pytest.MonkeyPatch, event: str = "push", ref: str = "refs/heads/dev") -> None:
    monkeypatch.setenv("GITHUB_EVENT_NAME", event)
    monkeypatch.setenv("GITHUB_REF", ref)
    monkeypatch.setenv("GITHUB_SHA", SHA)
    monkeypatch.setenv("GITHUB_REPOSITORY", "o/r")


def _runs(*names: tuple[str, str | None, str]) -> str:
    return json.dumps(
        {
            "total_count": len(names),
            "check_runs": [{"name": n, "conclusion": c, "app": {"slug": s}} for n, c, s in names],
        }
    )


def test_dev_push_of_a_green_pr_tree_skips_the_heavy_jobs(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _env(monkeypatch)
    fake = FakeRun()
    monkeypatch.setattr(subprocess, "run", fake)
    assert ci_push_gate.main() == 0
    assert capsys.readouterr().out == "full=false\n"
    assert fake.calls == [
        ["git", "rev-parse", SHA + "^{tree}", SHA + "^2^{tree}", SHA + "^2"],
        ["gh", "api", "repos/o/r/commits/" + PARENT + "/check-runs?per_page=100"],
    ]


@pytest.mark.parametrize(
    ("event", "ref"),
    [
        ("pull_request", "refs/pull/7/merge"),
        ("push", "refs/heads/main"),
        ("push", "refs/heads/devel"),
        ("workflow_dispatch", "refs/heads/dev"),
    ],
)
def test_other_events_and_branches_run_in_full_without_any_call(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], event: str, ref: str
) -> None:
    _env(monkeypatch, event, ref)
    fake = FakeRun()
    monkeypatch.setattr(subprocess, "run", fake)
    assert ci_push_gate.main() == 0
    assert capsys.readouterr().out == "full=true\n"
    assert fake.calls == []


def test_missing_environment_runs_in_full(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    for name in ("GITHUB_EVENT_NAME", "GITHUB_REF", "GITHUB_SHA", "GITHUB_REPOSITORY"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(subprocess, "run", FakeRun())
    assert ci_push_gate.main() == 0
    assert capsys.readouterr().out == "full=true\n"


@pytest.mark.parametrize(
    "git",
    [
        subprocess.CalledProcessError(128, ["git"], "", "fatal: bad revision"),
        f"{TREE}\n{OTHER_TREE}\n{PARENT}\n",
    ],
    ids=["no-second-parent", "trees-differ"],
)
def test_a_push_that_is_not_an_up_to_date_merge_runs_in_full(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], git: Any
) -> None:
    _env(monkeypatch)
    fake = FakeRun(git=git)
    monkeypatch.setattr(subprocess, "run", fake)
    assert ci_push_gate.main() == 0
    assert capsys.readouterr().out == "full=true\n"
    assert "gh" not in fake.tools()


@pytest.mark.parametrize(
    "gh",
    [
        _runs(("check", "success", "github-actions"), ("test", "success", "github-actions")),
        _runs(("test", "skipped", "github-actions"), ("stack-smoke", "success", "github-actions")),
        _runs(("test", "failure", "github-actions"), ("stack-smoke", "success", "github-actions")),
        _runs(("test", "success", "other-app"), ("stack-smoke", "success", "github-actions")),
        _runs(),
        _runs(
            ("test", "success", "github-actions"),
            ("test", "failure", "github-actions"),
            ("stack-smoke", "success", "github-actions"),
        ),
        _runs(
            ("test", "success", "github-actions"),
            ("test", None, "github-actions"),
            ("stack-smoke", "success", "github-actions"),
        ),
        _runs(
            ("test", "success", "github-actions"),
            ("test", "cancelled", "github-actions"),
            ("stack-smoke", "success", "github-actions"),
        ),
    ],
    ids=[
        "smoke-missing",
        "test-skipped",
        "test-failed",
        "other-app",
        "empty",
        "success-then-failure",
        "success-and-running",
        "success-and-cancelled",
    ],
)
def test_a_head_without_green_heavy_jobs_runs_in_full(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], gh: str
) -> None:
    _env(monkeypatch)
    monkeypatch.setattr(subprocess, "run", FakeRun(gh=gh))
    assert ci_push_gate.main() == 0
    assert capsys.readouterr().out == "full=true\n"


@pytest.mark.parametrize(
    "gh",
    [
        subprocess.CalledProcessError(1, ["gh"], "", "HTTP 502"),
        subprocess.TimeoutExpired(["gh"], 30),
        "not json",
        "[]",
        '{"check_runs": [{"name": "test"}]}',
        json.dumps({"total_count": 101, "check_runs": GREEN}),
    ],
    ids=["gh-error", "timeout", "bad-json", "list", "no-conclusion", "more-pages"],
)
def test_a_failed_or_odd_api_answer_runs_in_full(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], gh: Any
) -> None:
    _env(monkeypatch)
    monkeypatch.setattr(subprocess, "run", FakeRun(gh=gh))
    assert ci_push_gate.main() == 0
    assert capsys.readouterr().out == "full=true\n"


def test_the_reason_goes_to_stderr(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _env(monkeypatch)
    monkeypatch.setattr(subprocess, "run", FakeRun())
    ci_push_gate.main()
    assert PARENT in capsys.readouterr().err
    _env(monkeypatch, "push", "refs/heads/main")
    ci_push_gate.main()
    assert capsys.readouterr().err != ""


def test_ci_skips_exactly_the_jobs_the_gate_checks() -> None:
    ci = yaml.safe_load((ROOT / ".github/workflows/ci.yml").read_text("utf-8"))
    jobs: dict[str, Any] = ci["jobs"]
    gated = {
        job_id
        for job_id, job in jobs.items()
        if "needs.check.outputs.full != 'false'" in str(job.get("if"))
    }
    assert gated == {"test", "stack-smoke"}
    assert gated == set(ci_push_gate.SKIPPED_JOBS)
    for job_id in gated:
        assert jobs[job_id].get("needs") == "check"
        assert "!github.event.pull_request.draft" in str(jobs[job_id].get("if"))

    check = jobs["check"]
    assert check.get("outputs") == {"full": "${{ steps.push_gate.outputs.full }}"}
    steps: list[dict[str, Any]] = check["steps"]
    gates = [i for i, step in enumerate(steps) if step.get("id") == "push_gate"]
    assert len(gates) == 1
    gate = steps[gates[0]]
    assert gate.get("run") == 'python3 scripts/ci_push_gate.py >> "$GITHUB_OUTPUT"'
    assert gate.get("continue-on-error") is True
    assert gate.get("if") == "github.event_name == 'push' && github.ref == 'refs/heads/dev'"
    assert gate.get("env") == {"GH_TOKEN": "${{ github.token }}"}
    uses = [str(step.get("uses", "")) for step in steps]
    checkout = [i for i, u in enumerate(uses) if u.startswith("actions/checkout")]
    setup_uv = [i for i, u in enumerate(uses) if u.startswith("astral-sh/setup-uv")]
    assert checkout
    assert setup_uv
    assert checkout[0] < gates[0] < setup_uv[0]

    assert ci.get("permissions") == {"contents": "read", "pull-requests": "read", "checks": "read"}
    assert "needs.check.outputs.full" not in str(jobs["red-evidence"].get("if"))
