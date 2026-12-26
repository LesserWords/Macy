"""Spec and ADR traceability check (H2-05, #43).

1. Every `#### Scenario` in a started OpenSpec change (any ticked task) has a
   `- **Tests:**` line whose `tests/<file>.py::<test>` IDs exist. A web test counts as
   `web/src/<file>.test.tsx::<test title>`; a web file without a title only has to
   exist (#353). A scenario with a
   `- **Slice:** S<n>` line is checked only once that slice is ticked in `tasks.md`
   (on any of its lines). A `Slice:` line that names no slice of `tasks.md` fails.
2. Every ADR `macy-claims` block matches Compose and the engine:
   `containers.<tier>` = services without `profiles`;
   `remote_mcp_default.<tier>` = `remote-mcp` in the tier's default capabilities.
3. Every `MODIFIED` requirement header of an open change exists in the main spec (#242).
4. Every relative link in a tracked `.md` file points to an existing file (#243).
"""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path
from typing import Any
from urllib.parse import unquote

import yaml

COMPOSE = {"pocket": "infra/compose.pocket.yaml", "team": "infra/compose.team.yaml"}
ENV_KEY = "MACY_DEFAULT_CAPABILITIES"
_TEST_ID = re.compile(r"(tests/[\w/.-]+\.py)::(test_\w+)")
_WEB_TEST_ID = re.compile(r"(web/src/[\w/.-]+\.tsx?)(?:::([^`]+))?")
# `it(` or `test(` at the start of a line, with an optional `.each(...)`: on one line, or closed
# by a line with the indent of the call. `.skip` and `describe` do not count.
_WEB_CALL = (
    r"^([ \t]*)(?:it|test)(?:\.each\((?:(?:(?!=>)[^\n])*"
    r"|[^\n]*\n(?:(?:\1[ \t]+[^\n]*)?\n)*\1\]?[^\n()]*)\))?"
)
_WEB_TITLE = r"\(\s*([\"'`])%s\2\s*,"
_CLAIMS = re.compile(r"```macy-claims\n(.*?)```", re.DOTALL)
_ENV_DEFAULT = re.compile(r"\$\{\w+:-([^}]*)\}")
_TASK_SLICE = re.compile(r"^\s*- \[([ x])\] \*\*(S\d+[a-z]?)\b", re.MULTILINE)
_SLICE = re.compile(r"^\s*- \*\*Slice:\*\*\s*(S\d+[a-z]?)\b", re.MULTILINE)
_REQUIREMENT = re.compile(r"^### Requirement:(.*)$", re.MULTILINE)
_MODIFIED = re.compile(r"^## MODIFIED Requirements\s*$(.*?)(?=^## |\Z)", re.MULTILINE | re.DOTALL)
_INLINE_LINK = re.compile(r"!?\[[^\]]*\]\(\s*(<[^>]+>|[^)\s]+)")
_REF_LINK = re.compile(r"^\s*\[[^\]^][^\]]*\]:\s*(\S+)")  # not a footnote `[^1]:`
_CODE_SPAN = re.compile(r"`[^`]*`")
_EXTERNAL = re.compile(r"^([a-zA-Z][\w+.-]*:|#|/)")  # URL scheme, in-page anchor, absolute path


def _missing_test(root: Path, path: str, name: str) -> bool:
    file = root / path
    if not file.is_file() or not name:  # a web file named without a title must only exist
        return not file.is_file()
    pattern = rf"def {name}\b" if file.suffix == ".py" else _WEB_CALL + _WEB_TITLE % re.escape(name)
    return not re.search(pattern, file.read_text(encoding="utf-8"), re.MULTILINE)


def scenario_violations(root: Path) -> list[str]:
    """Scenarios in started OpenSpec changes that name no existing test."""
    out: list[str] = []
    changes = root / "openspec" / "changes"
    for change in sorted(p for p in changes.glob("*") if p.is_dir() and p.name != "archive"):
        tasks = change / "tasks.md"
        plan = tasks.read_text(encoding="utf-8") if tasks.is_file() else ""
        if "- [x]" not in plan:
            continue  # proposed, not started
        found = _TASK_SLICE.findall(plan)
        known = {sid for _, sid in found}
        ticked = {sid for box, sid in found if box == "x"}  # #223: any ticked line counts
        for spec in sorted(change.glob("specs/**/spec.md")):
            text = spec.read_text(encoding="utf-8")
            for block in re.split(r"^#### Scenario", text, flags=re.MULTILINE)[1:]:
                block = re.split(r"^#{1,4} ", block, maxsplit=1, flags=re.MULTILINE)[0]
                title = block.splitlines()[0].strip(": ")
                owner = _SLICE.search(block)
                if owner and owner.group(1) not in known:
                    out.append(
                        f"{spec.relative_to(root).as_posix()} › {title}: unknown slice "
                        f"{owner.group(1)} (no `- [ ] **{owner.group(1)}.` in tasks.md)"
                    )
                    continue
                if owner and owner.group(1) not in ticked:
                    continue  # its slice is not built yet
                slice_note = f" (slice {owner.group(1)})" if owner else ""
                where = f"{spec.relative_to(root).as_posix()} › {title}{slice_note}"
                line = next((ln for ln in block.splitlines() if "**Tests:**" in ln), "")
                ids = _TEST_ID.findall(line) + _WEB_TEST_ID.findall(line)
                if not any(name for _, name in ids):
                    out.append(f"{where}: no `- **Tests:** tests/...::test_...` line")
                out += [
                    f"{where}: {p}{'::' if n else ''}{n} not found"
                    for p, n in ids
                    if _missing_test(root, p, n)
                ]
    return out


def _services(root: Path, tier: str) -> dict[str, Any]:
    data = yaml.safe_load((root / COMPOSE[tier]).read_text(encoding="utf-8"))
    return dict(data.get("services") or {})


def _remote_mcp_default(root: Path, tier: str) -> bool:
    for svc in _services(root, tier).values():
        raw = (svc.get("environment") or {}).get(ENV_KEY) if isinstance(svc, dict) else None
        if raw:
            match = _ENV_DEFAULT.fullmatch(str(raw))
            return "remote-mcp" in (match.group(1) if match else str(raw)).split(",")
    from engine.capabilities import registry  # noqa: PLC0415 - only for tiers without the env

    return bool(registry.get_capability("remote-mcp").default_enabled)


def _engine_reads_env(root: Path) -> bool:
    return any(ENV_KEY in p.read_text(encoding="utf-8") for p in (root / "engine").rglob("*.py"))


def _check_claim(root: Path, key: str, tier: str, value: Any) -> str | None:
    if key == "containers":
        actual = sorted(n for n, s in _services(root, tier).items() if not s.get("profiles"))
        return None if sorted(value) == actual else f"containers.{tier}: compose has {actual}"
    actual_default = _remote_mcp_default(root, tier)
    if actual_default != value:
        return f"remote_mcp_default.{tier}: config gives {actual_default}"
    if value and not _engine_reads_env(root):
        return f"remote_mcp_default.{tier}: no engine code reads {ENV_KEY}"
    return None


def claim_violations(root: Path) -> list[str]:
    """ADR `macy-claims` entries that do not match Compose or engine config."""
    out: list[str] = []
    for adr in sorted((root / "docs" / "adr").glob("ADR-*.md")):
        for block in _CLAIMS.findall(adr.read_text(encoding="utf-8")):
            for key, tiers in (yaml.safe_load(block) or {}).items():
                if key not in ("containers", "remote_mcp_default") or not isinstance(tiers, dict):
                    out.append(f"{adr.name}: unknown claim '{key}'")
                    continue
                for tier, value in tiers.items():
                    problem = (
                        f"unknown tier '{tier}'"
                        if tier not in COMPOSE
                        else _check_claim(root, key, tier, value)
                    )
                    if problem:
                        out.append(f"{adr.name}: {problem}")
    return out


def _headers(text: str) -> list[str]:
    return [h.strip() for h in _REQUIREMENT.findall(text)]


def modified_header_violations(root: Path) -> list[str]:
    """`MODIFIED` requirement headers of open changes that the main spec does not have."""
    out: list[str] = []
    # The glob reaches only open changes: archived ones sit one level deeper.
    for delta in sorted((root / "openspec" / "changes").glob("*/specs/*/spec.md")):
        change = delta.parents[2]
        modified = _MODIFIED.search(delta.read_text(encoding="utf-8"))
        main = root / "openspec" / "specs" / delta.parent.name / "spec.md"
        known = set(_headers(main.read_text(encoding="utf-8"))) if main.is_file() else set()
        for header in _headers(modified.group(1)) if modified else []:
            if header not in known:
                out.append(
                    f"{change.relative_to(root).as_posix()}: MODIFIED requirement '{header}' "
                    f"not in {main.relative_to(root).as_posix()}"
                )
    return out


def tracked_markdown(root: Path) -> list[str]:
    """Repo-relative paths of the `.md` files that git tracks."""
    return subprocess.run(  # noqa: S603 - fixed argv
        ["git", "-C", str(root), "ls-files", "-z", "*.md"],  # noqa: S607
        check=True,
        capture_output=True,
        encoding="utf-8",
    ).stdout.split("\0")[:-1]


def _broken_targets(folder: Path, line: str) -> list[str]:
    line = _CODE_SPAN.sub("", line)
    targets = [t.strip("<>") for t in _INLINE_LINK.findall(line) + _REF_LINK.findall(line)]
    return [
        t
        for t in targets
        if not _EXTERNAL.match(t)
        and (path := unquote(t.split("#")[0].split("?")[0]))
        and not (folder / path).exists()
    ]


def link_violations(root: Path, files: list[str]) -> list[str]:
    """Relative links in `files` (repo-relative `.md` paths) whose target does not exist."""
    out: list[str] = []
    for name in files:
        file = root / name
        fenced = False
        for number, line in enumerate(file.read_text(encoding="utf-8").splitlines(), 1):
            if line.lstrip().startswith(("```", "~~~")):
                fenced = not fenced
            elif not fenced:
                out += [f"{name}:{number}: {t}" for t in _broken_targets(file.parent, line)]
    return out


def main() -> int:
    root = Path(__file__).resolve().parent.parent
    problems = (
        scenario_violations(root)
        + claim_violations(root)
        + modified_header_violations(root)
        + link_violations(root, tracked_markdown(root))
    )
    for problem in problems:
        print(f"traceability: {problem}", file=sys.stderr)
    print(f"traceability: {'FAILED' if problems else 'ok'} ({len(problems)} problems)")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
