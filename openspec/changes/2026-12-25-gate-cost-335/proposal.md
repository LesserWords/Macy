# Proposal

**Plan Item:** none — process issue #335
**Features:** `F20`
**ADRs:** `ADR-006`, `ADR-018`

## Why

One failed test costs a second full gate run of 35 to 45 minutes. In December one failure came from a web build that was older than the web sources, and nothing in the gate reads the age of the build.

## What Changes

- `scripts/check_web_build.sh` stops when `web/dist` is missing or older than its sources, and names the command to run. `scripts/check.sh` calls it first. The CI job `test` calls it after its build.
- `sh scripts/check.sh --after-tests <test>...` is the short way back after a full run that failed only in named tests. It runs every step, but pytest runs only those tests and adds their coverage to the coverage of the full run.
- The full pytest run uses `pytest-xdist`. Each worker gets a fresh copy of the migrated test database, so a run leaves no rows in `macy_test`.
- The throwaway test database (`infra/compose.test-db.yaml`) skips disk syncs.
- Two flaky tests are fixed, because a parallel run makes them fail more often:
  - Studio could drop a draft that was opened in the moment the list appeared (#343). The effect that drops older opens now runs before the first click can reach the page.
  - The browser journeys wait up to 20 s for an expected state, not 5 s (#344).
- `.agents/scripts/flaky.py` is removed. Nothing called it, and it reads reports that this repository does not write. The rule stays: file an issue and re-run once.

## Out of Scope

- Running fewer tests: the gate needs the whole suite for the coverage rules.
- Parallel web tests: Vitest already runs its files in parallel.

## Capabilities

### Modified Capabilities
- `tooling`: the gate checks the web build, has a short way back and runs pytest in parallel.
