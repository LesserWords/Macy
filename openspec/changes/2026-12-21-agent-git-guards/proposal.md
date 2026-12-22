# Proposal

**Plan Item:** none — process fixes from the 2026-12-21 orchestrated run
**Features:** `F20`
**ADRs:** `ADR-006`, `ADR-043`

## Why

git reads `GIT_DIR`, `GIT_WORK_TREE` and `GIT_INDEX_FILE` before `cwd`. With them exported, tests that run `git init` and `git commit` in a temporary folder rewrote the shared repository config and stopped other sessions.

## What Changes

- Tests drop these variables, and so does the test run of `red_evidence.py`.
- `check.sh` stops when `GIT_DIR` or `GIT_WORK_TREE` is set.
- `scripts/close_merged_issues.py` closes the issues that a PR merged into `dev` names with `Closes #n`.

## Out of Scope

- A workflow that closes issues (CI cost).

## Capabilities

### Modified Capabilities
- `tooling`: git isolation of tests and the gate; issue close after a merge into `dev`.
