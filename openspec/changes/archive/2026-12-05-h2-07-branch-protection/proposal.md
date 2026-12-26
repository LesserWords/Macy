# Proposal

**Plan Item:** `H2-07` — CI Required Checks & Branch Protection Runbook
**Issue:** #43
**Features:** `F20`
**ADRs:** `ADR-019`, `ADR-043`

## Why

`dev` has no branch protection, so a PR can merge with a red or missing check. The required-check list must follow the CI jobs, or a new job is never enforced.

## What Changes

- `docs/runbook.md` gets a "Branch Protection (`H2-07`)" section: one JSON payload for `dev` and `main` (all 8 CI jobs required, strict, 1 review, no force-push, no deletion) and the `gh api` commands to apply it.
- `tests/test_h2_07_branch_protection.py` fails when the payload checks and the `ci.yml` jobs differ.
- The `web` job from `H1-07` already exists; this change does not add a job.

## Out of Scope

- Changing repository settings. The product owner runs the commands.

## Capabilities

### New Capabilities
- None.

### Modified Capabilities
- `operations`: The runbook defines branch protection that requires every CI job.
