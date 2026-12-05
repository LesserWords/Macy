# operations Delta Specification

## ADDED Requirements

### Requirement: Branch protection requires every CI job
The runbook SHALL give one branch-protection payload for `dev` and `main` that requires every job in `.github/workflows/ci.yml`, one approving review, and blocks force-push and deletion. A test SHALL fail when the payload checks and the CI jobs differ (`ADR-019`, `F20`).

#### Scenario: New CI job without a required check
- **WHEN** a job is added to `ci.yml` but not to the runbook payload
- **THEN** `test_required_checks_match_ci_jobs` fails
- **Tests:** `tests/test_h2_07_branch_protection.py::test_required_checks_match_ci_jobs`

#### Scenario: Protection settings
- **WHEN** the owner applies the payload
- **THEN** merges need 1 review and green, up-to-date checks; force-push and deletion are blocked
- **Tests:** `tests/test_h2_07_branch_protection.py::test_protection_needs_review_and_blocks_force_push_and_deletion`, `tests/test_h2_07_branch_protection.py::test_runbook_gives_commands_for_dev_and_main`
