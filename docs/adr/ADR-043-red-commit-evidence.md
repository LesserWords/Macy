# ADR-043: Red-Commit Evidence Checked in CI

**Status:** Accepted · **Date:** 2026-12-05 · **Deciders:** Product owner (approved the `H2` plan, #43)
**Related:** features F20, ADR-018, ADR-019, [H2-06](../plans/H2.md#h2-06)

> **Reference:** [H2 plan](../plans/H2.md) · [PR template](../../.github/pull_request_template.md) · [Developer guide §4](../guides/developer-guide.md#4-quality-gates--testing) · issue #43

## Context
`AGENTS.md` requires test-first work: a failing test before the code that makes it pass. Squash-merge removes the PR commits from `dev`, so the red step leaves no record. Before `H2-06`, the PR template only asked the author to tick a box or paste red output. Nothing checked that the red tests failed, or that they failed for the right reason (a failed assertion, not an import error).

## Options considered
| Option | Complexity | Cost | Fit |
|---|---|---|---|
| A. Documented `test(red):` commit only (author may use `SKIP=mypy`) | Low | None | Weak: nothing checks it |
| B. CI job only, red output optional | Medium | One extra CI job | Needs a commit to check out |
| **C. Both** (chosen): `test(red):` commit convention, verified by CI job `red-evidence` | Medium | One extra CI job | Strong: evidence is checked before squash-merge |

## Decision
1. A PR that adds or changes a `test_*.py` file or a web test file (`web/src/**/*.test.*`, `web/src/**/*.spec.*`, #244) holds at least one commit whose subject starts with `test(red):`. The commit adds the new tests and, if necessary, a typed stub. Use `SKIP=mypy git commit …` only when a stub cannot be typed.
2. CI job `red-evidence` runs `scripts/red_evidence.py --base origin/<base>`. For each `test(red):` commit, it checks out that commit in a temporary worktree and runs the test files that the commit added or changed. The job passes when pytest exits with code `1` (tests ran and failed). Collection or usage errors (exit `2`–`5`) do not count as red. A failure on `NotImplementedError`, `ImportError`, `AttributeError`, `NameError`, an undefined table or column, or a missing route name fails the job and names the test (#212). Web test files run too: first `tsc --noEmit` in `web/`, then Vitest. A TypeScript error, a file that fails to load, a `TypeError`, a `ReferenceError` or a `SyntaxError` fails the job and names the file (#244).
3. A PR with no `test_*.py` and no web test change needs no red commit.
4. A refactor PR with no behavior change opts out with the commit trailer `Red-Evidence: not-applicable (<reason>)`. A test-only synchronization or flake fix also opts out. It changes tests only, makes no product change, and cannot fail on demand in a `test(red):` commit. Reviewers check the reason.

```mermaid
flowchart TD
    PR["PR commits base..HEAD"] --> T{"Changes test_*.py or a web test?"}
    T -- "No" --> Pass["pass"]
    T -- "Yes" --> X{"Red-Evidence trailer?"}
    X -- "Yes" --> Pass
    X -- "No" --> R{"test(red): commit?"}
    R -- "No" --> Fail["fail"]
    R -- "Yes" --> Run["Run its new tests at that commit"]
    Run -- "pytest exit 1 or failed web tests" --> Pass
    Run -- "other exit" --> Fail
```

**Update 2026-12-22 (#270):** PRs into `dev` now use merge commits ([ADR-019](ADR-019-git-ci-pr-workflow.md)), so each `test(red):` commit stays in the history of `dev`. The CI job `red-evidence` stays: it proves the red step before the merge.

## Consequences
- Easier: Reviewers see verified red evidence without reading logs. Test-first work is checked, not trusted.
- Harder: Authors keep the red commit separate (no amend into the green commit before push). The job needs the test database, so it costs one more CI job with PostgreSQL.
- The check runs whole test files. A red commit whose file also holds an unrelated failing test passes; reviewers still read the red output in the PR body.

## Revisit when
- The job blocks more than two valid PRs in one milestone, or
- `H2-07` makes `red-evidence` a required check and the trailer is used on more than 10% of PRs.

## Action items
- [x] H2-06 — Add `scripts/red_evidence.py`, CI job `red-evidence`, and PR template wording.
- [ ] H2-07 — Add `red-evidence` to the required checks list.
