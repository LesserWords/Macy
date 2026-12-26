"""H2-05 tests: OpenSpec scenarios name real tests; ADR claims match Compose (#43)."""

from __future__ import annotations

import time
from pathlib import Path

import pytest

from engine.capabilities import registry
from scripts.check_traceability import (
    claim_violations,
    link_violations,
    modified_header_violations,
    scenario_violations,
    tracked_markdown,
)

ROOT = Path(__file__).resolve().parent.parent
SPEC = """# tooling Delta Specification

## ADDED Requirements

### Requirement: Demo
The system SHALL demo.

#### Scenario: Demo
- **WHEN** x
- **THEN** y
{tests}
"""
TEAM = """services:
  db: {{image: postgres}}
  app:
    image: macy
    environment:
      MACY_DEFAULT_CAPABILITIES: ${{MACY_DEFAULT_CAPABILITIES:-{caps}}}
  mcp: {{image: macy, profiles: [mcp]}}
"""
CLAIMS = "```macy-claims\n{body}\n```\n"


def _change(root: Path, *, tests: str, started: bool = True) -> None:
    change = root / "openspec" / "changes" / "2026-01-01-demo"
    (change / "specs" / "tooling").mkdir(parents=True)
    (change / "tasks.md").write_text(f"- [{'x' if started else ' '}] 1. Demo\n", encoding="utf-8")
    (change / "specs" / "tooling" / "spec.md").write_text(
        SPEC.format(tests=tests), encoding="utf-8"
    )
    (root / "tests").mkdir(exist_ok=True)
    (root / "tests" / "test_demo.py").write_text("def test_demo():\n    pass\n", encoding="utf-8")


def _adr(root: Path, body: str, *, caps: str = "core-compliance,remote-mcp") -> None:
    (root / "docs" / "adr").mkdir(parents=True)
    (root / "docs" / "adr" / "ADR-900-demo.md").write_text(
        "# ADR-900\n\n" + CLAIMS.format(body=body), encoding="utf-8"
    )
    (root / "infra").mkdir()
    (root / "infra" / "compose.team.yaml").write_text(TEAM.format(caps=caps), encoding="utf-8")
    (root / "engine").mkdir()
    (root / "engine" / "config.py").write_text(
        'import os\nCAPS = os.environ.get("MACY_DEFAULT_CAPABILITIES")\n', encoding="utf-8"
    )


def test_repo_scenarios_name_existing_tests() -> None:
    """Scenario → test: every scenario in a started change names a test that exists."""
    assert scenario_violations(ROOT) == []


@pytest.mark.parametrize(
    ("tests", "started", "bad"),
    [
        ("", True, True),
        ("- **Tests:** `tests/test_demo.py::test_missing`", True, True),
        ("- **Tests:** `tests/nope.py::test_demo`", True, True),
        ("- **Tests:** `tests/test_demo.py::test_demo`", True, False),
        ("", False, False),
    ],
)
def test_scenario_check_finds_missing_tests(
    tmp_path: Path, tests: str, started: bool, bad: bool
) -> None:
    """Scenario → test: no or unknown test ID fails; a change not started is skipped."""
    _change(tmp_path, tests=tests, started=started)
    assert bool(scenario_violations(tmp_path)) is bad


WEB_TEST = """describe("Drafts", () => {
  it("says why a save failed", () => {});
  it.each([
    ["a"],
  ])("opens %s", async (name) => {});
  it.each(CASES)("closes %s", async (name) => {});
  it(
    "keeps a long title",
    () => {},
  );
  it.skip.each([["a"]])("is skipped", () => {});
  it.each([
    ["a"],
  ])("compares", (name) => {
    expect(foo())("Not a call of it", 1);
  });
  // it("is commented out", () => {});
});
describe.each([["a"]])("Group %s", () => {});
expect(screen.getByText("Not a test", { exact: false }));
"""


@pytest.mark.parametrize(
    ("web", "problem"),
    [
        ("web/src/Demo.test.tsx::says why a save failed", None),
        ("web/src/Demo.test.tsx::opens %s", None),
        ("web/src/Demo.test.tsx::closes %s", None),
        ("web/src/Demo.test.tsx::keeps a long title", None),
        ("web/src/Demo.test.tsx::Drafts", "not found"),
        ("web/src/Demo.test.tsx::Group %s", "not found"),
        ("web/src/Demo.test.tsx::is skipped", "not found"),
        ("web/src/Demo.test.tsx::Not a call of it", "not found"),
        ("web/src/Demo.test.tsx::is commented out", "not found"),
        ("web/src/Demo.test.tsx::Not a test", "not found"),
        ("web/src/Gone.test.tsx::says why a save failed", "not found"),
        ("web/src/Demo.test.tsx", "no `- **Tests:**"),
    ],
)
def test_scenario_check_accepts_a_web_test_by_file_and_title(
    tmp_path: Path, web: str, problem: str | None
) -> None:
    """#353: a web test counts by file and title; a file alone or a wrong title fails."""
    _change(tmp_path, tests=f"- **Tests:** `{web}`")
    (tmp_path / "web" / "src").mkdir(parents=True)
    (tmp_path / "web" / "src" / "Demo.test.tsx").write_text(WEB_TEST, encoding="utf-8")
    problems = scenario_violations(tmp_path)
    assert len(problems) == (0 if problem is None else 1)
    assert problem is None or problem in problems[0]


@pytest.mark.parametrize(("web", "missing"), [("Demo", False), ("Gone", True)])
def test_scenario_check_finds_a_missing_web_file_beside_a_python_test(
    tmp_path: Path, web: str, missing: bool
) -> None:
    """#353: a web file named without a title must still exist."""
    file = f"web/src/{web}.test.tsx"
    _change(tmp_path, tests=f"- **Tests:** `tests/test_demo.py::test_demo`, `{file}`")
    (tmp_path / "web" / "src").mkdir(parents=True)
    (tmp_path / "web" / "src" / "Demo.test.tsx").write_text(WEB_TEST, encoding="utf-8")
    problems = scenario_violations(tmp_path)
    assert [f"{file} not found" in p for p in problems] == ([True] if missing else [])


def test_scenario_check_reads_a_long_web_test_at_once(tmp_path: Path) -> None:
    """#353: the time to miss a title grew four times with each line of an `it.each` body."""
    _change(tmp_path, tests="- **Tests:** `web/src/Demo.test.tsx::gone`")
    (tmp_path / "web" / "src").mkdir(parents=True)
    body = "      step();\n" * 11
    (tmp_path / "web" / "src" / "Demo.test.tsx").write_text(
        f'  it.each(CASES)("opens %s", () => {{\n{body}  }});\n', encoding="utf-8"
    )
    start = time.perf_counter()
    problems = scenario_violations(tmp_path)
    assert time.perf_counter() - start < 1
    assert len(problems) == 1


SLICED_SPEC = """# tooling Delta Specification

## ADDED Requirements

### Requirement: Demo
The system SHALL demo.

#### Scenario: Built
- **WHEN** x
- **THEN** y
- **Slice:** S1
- **Tests:** `tests/test_demo.py::{s1_test}`

#### Scenario: Not built yet
- **WHEN** x
- **THEN** y
- **Slice:** S2
- **Tests:** `tests/test_demo.py::test_unbuilt`
"""


@pytest.mark.parametrize(("s1_test", "bad"), [("test_demo", False), ("test_missing", True)])
def test_scenario_check_skips_scenarios_of_unticked_slices(
    tmp_path: Path, s1_test: str, bad: bool
) -> None:
    """#213: with S1 ticked and S2 not, only S1 scenarios must name existing tests."""
    _change(tmp_path, tests="")
    change = tmp_path / "openspec" / "changes" / "2026-01-01-demo"
    (change / "tasks.md").write_text("- [x] **S1. Built**\n- [ ] **S2. Later**\n", "utf-8")
    (change / "specs" / "tooling" / "spec.md").write_text(
        SLICED_SPEC.format(s1_test=s1_test), encoding="utf-8"
    )
    problems = scenario_violations(tmp_path)
    assert bool(problems) is bad
    assert all("slice S1" in problem for problem in problems)


def test_a_slice_listed_twice_counts_as_ticked_when_any_line_is(tmp_path: Path) -> None:
    """#223: a duplicate unticked S1 line does not hide the S1 scenarios."""
    _change(tmp_path, tests="")
    change = tmp_path / "openspec" / "changes" / "2026-01-01-demo"
    plan = "- [x] **S1. Built**\n- [ ] **S1. Listed again**\n- [ ] **S2. Later**\n"
    (change / "tasks.md").write_text(plan, "utf-8")
    (change / "specs" / "tooling" / "spec.md").write_text(
        SLICED_SPEC.format(s1_test="test_missing"), encoding="utf-8"
    )
    problems = scenario_violations(tmp_path)
    assert len(problems) == 1
    assert "slice S1" in problems[0]


def test_a_slice_named_in_the_scenario_text_is_not_its_slice(tmp_path: Path) -> None:
    """#223 review: only a `- **Slice:**` line files a scenario, not the same text in WHEN."""
    _change(tmp_path, tests="")
    change = tmp_path / "openspec" / "changes" / "2026-01-01-demo"
    (change / "tasks.md").write_text("- [x] **S1. Built**\n- [ ] **S2. Later**\n", "utf-8")
    spec = SLICED_SPEC.format(s1_test="test_demo").replace(
        "- **WHEN** x", "- **WHEN** a line says `- **Slice:** S9`", 1
    )
    (change / "specs" / "tooling" / "spec.md").write_text(spec, encoding="utf-8")
    assert scenario_violations(tmp_path) == []


def test_scenario_with_an_unknown_slice_fails(tmp_path: Path) -> None:
    """#213 review: a `Slice:` line that names no slice in tasks.md fails, not skips."""
    _change(tmp_path, tests="")
    change = tmp_path / "openspec" / "changes" / "2026-01-01-demo"
    (change / "tasks.md").write_text("- [x] **S1. Built**\n", "utf-8")
    (change / "specs" / "tooling" / "spec.md").write_text(
        SLICED_SPEC.format(s1_test="test_demo").replace("S2", "S9"), encoding="utf-8"
    )
    problems = scenario_violations(tmp_path)
    assert len(problems) == 1
    assert "unknown slice S9" in problems[0]


def test_repo_adrs_carry_claims_that_match_compose() -> None:
    """ADR claims → config: ADR-038 and ADR-039 have `macy-claims` blocks that hold."""
    for adr in ("ADR-038", "ADR-039"):
        text = next((ROOT / "docs" / "adr").glob(f"{adr}-*.md")).read_text(encoding="utf-8")
        assert "```macy-claims" in text, adr
    assert claim_violations(ROOT) == []


@pytest.mark.parametrize(
    ("body", "caps", "bad"),
    [
        ("containers:\n  team: [db, app]", "core-compliance", False),
        ("containers:\n  team: [db, app, mcp]", "core-compliance", True),
        ("remote_mcp_default:\n  team: true", "core-compliance,remote-mcp", False),
        ("remote_mcp_default:\n  team: true", "core-compliance", True),
        ("color: blue", "core-compliance", True),
        ("containers:\n  galaxy: [db]", "core-compliance", True),
    ],
)
def test_claim_check_compares_compose(tmp_path: Path, body: str, caps: str, bad: bool) -> None:
    """ADR claims → config: wrong containers, wrong default, unknown key or tier fail."""
    _adr(tmp_path, body, caps=caps)
    assert bool(claim_violations(tmp_path)) is bad


def test_claim_check_needs_the_engine_to_read_the_default(tmp_path: Path) -> None:
    """ADR claims → config: a Compose default that no engine code reads does not count."""
    _adr(tmp_path, "remote_mcp_default:\n  team: true")
    (tmp_path / "engine" / "config.py").write_text("CAPS = None\n", encoding="utf-8")
    assert claim_violations(tmp_path) != []


def test_default_capabilities_follow_the_stack_setting(monkeypatch: pytest.MonkeyPatch) -> None:
    """Team stack: `MACY_DEFAULT_CAPABILITIES` decides a new workspace's capabilities."""
    monkeypatch.setenv("MACY_DEFAULT_CAPABILITIES", "core-compliance,remote-mcp")
    assert registry.normalize_enabled_capabilities(None) == ["core-compliance", "remote-mcp"]
    monkeypatch.delenv("MACY_DEFAULT_CAPABILITIES")
    assert "remote-mcp" not in registry.normalize_enabled_capabilities(None)


def test_check_runs_in_check_sh_and_ci() -> None:
    """Delivery: the check runs in `scripts/check.sh` and CI job `check`."""
    assert "scripts/check_traceability.py" in (ROOT / "scripts" / "check.sh").read_text("utf-8")
    ci = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    assert "scripts/check_traceability.py" in ci.split("  test:")[0]


MODIFIED_SPEC = """# tooling Delta Specification

## MODIFIED Requirements

### Requirement: {header}
The system SHALL demo.

## ADDED Requirements

### Requirement: Brand new
The system SHALL be new.
"""


def _modified(root: Path, change: str, header: str) -> None:
    spec = root / "openspec" / "changes" / change / "specs" / "tooling" / "spec.md"
    spec.parent.mkdir(parents=True)
    spec.write_text(MODIFIED_SPEC.format(header=header), encoding="utf-8")


def test_modified_header_check_finds_missing_headers(tmp_path: Path) -> None:
    """#242: an open change that modifies a header the main spec lacks fails; archive skips."""
    main = tmp_path / "openspec" / "specs" / "tooling" / "spec.md"
    main.parent.mkdir(parents=True)
    main.write_text("# tooling\n\n### Requirement: Demo\nThe system SHALL demo.\n", "utf-8")
    _modified(tmp_path, "2026-01-01-ok", "Demo")
    _modified(tmp_path, "2026-01-02-ghost", "Ghost")
    _modified(tmp_path, "archive/2026-01-03-old", "Ghost")
    assert modified_header_violations(tmp_path) == [
        "openspec/changes/2026-01-02-ghost: MODIFIED requirement 'Ghost' "
        "not in openspec/specs/tooling/spec.md"
    ]


def test_repo_modified_headers_exist_in_main_specs() -> None:
    """#242: every open change in this repo modifies only headers the main spec has."""
    assert modified_header_violations(ROOT) == []


LINKS = """# Demo

See [ok](b.md), [gone](missing.md), [web](https://example.com/x.md) and [top](#demo).
![pic](img/none.png "Title")
Code `[x](nope.md)` is skipped.
```
[y](nope.md)
```
[ref]: ../absent.md
[sec](b.md#part) [abs](/root.md) [mail](mailto:a@b.c)
[^1]: A footnote, not a link.
"""


def test_link_check_finds_broken_relative_links(tmp_path: Path) -> None:
    """#243: broken relative links fail with file and line; URLs, anchors, code are skipped."""
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "a.md").write_text(LINKS, encoding="utf-8")
    (tmp_path / "docs" / "b.md").write_text("# B\n", encoding="utf-8")
    assert link_violations(tmp_path, ["docs/a.md", "docs/b.md"]) == [
        "docs/a.md:3: missing.md",
        "docs/a.md:4: img/none.png",
        "docs/a.md:9: ../absent.md",
    ]


def test_repo_relative_links_resolve() -> None:
    """#243: every relative link in a tracked `.md` file of this repo resolves."""
    assert link_violations(ROOT, tracked_markdown(ROOT)) == []
