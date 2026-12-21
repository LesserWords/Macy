# Design — `H2-07` Branch Protection Runbook

> **Reference:** [H2 plan](../../../../docs/plans/H2.md#h2-07) · [Runbook](../../../../docs/runbook.md) · issue #43

```mermaid
flowchart LR
    CI[".github/workflows/ci.yml jobs"] --> Test{"set equal?"}
    Runbook["runbook JSON payload checks"] --> Test
    Test -- "yes" --> Owner["owner runs gh api PUT for dev and main"]
    Test -- "no" --> Fail["pytest fails"]
```

- Jobs have no `name:`, so each status-check context is the job ID.
- `enforce_admins: false`: a sole maintainer cannot approve their own PR, so the owner merges with `--admin` after all checks pass.

## Red Evidence

```text
FAILED test_required_checks_match_ci_jobs
FAILED test_protection_needs_review_and_blocks_force_push_and_deletion
FAILED test_runbook_gives_commands_for_dev_and_main
```
