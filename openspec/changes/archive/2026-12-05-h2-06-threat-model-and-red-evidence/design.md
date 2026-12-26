# Design — `H2-06` Threat Model, Red-Commit Evidence & Milestone Exit Review

> **Reference:** [ADR-043](../../../../docs/adr/ADR-043-red-commit-evidence.md) · [H2 plan](../../../../docs/plans/H2.md#h2-06) · issue #43

```mermaid
flowchart LR
    Red["test(red): commit"] --> Green["green commit"] --> PR["PR"]
    PR --> Job["CI red-evidence\n(worktree at red commit, pytest exit 1)"]
    PR --> TM["Threat model section\n+ /security-review"]
    PR --> Merge["squash-merge to dev"]
    Merge --> Gate["Milestone exit review\n(architecture + security)"]
```

- `scripts/red_evidence.py` uses `git worktree add --detach` so it never changes the CI checkout.
- It runs only the test files that the red commit added or changed. Pytest exit `1` is red; exit `2`–`5` (interrupted, internal, usage, no tests) is not.
- The CI job needs PostgreSQL because red tests may use `db_conn` (`H2-01` settings).

## Red Evidence (local, stub `main()` returns `0`)

```text
FAILED tests/test_h2_06_templates.py::test_pr_templates_have_threat_model_section[.github/pull_request_template.md]
FAILED tests/test_h2_06_templates.py::test_pr_templates_have_threat_model_section[docs/templates/pr-plan.md]
FAILED tests/test_h2_06_templates.py::test_every_exit_gate_has_architecture_and_security_review[H1]
FAILED tests/test_h2_06_templates.py::test_every_exit_gate_has_architecture_and_security_review[M15]
FAILED tests/test_h2_06_templates.py::test_every_exit_gate_has_architecture_and_security_review[M16]
FAILED tests/test_h2_06_templates.py::test_every_exit_gate_has_architecture_and_security_review[M17]
FAILED tests/test_h2_06_templates.py::test_missing_red_commit_fails - AssertionError: assert 0 == 1
FAILED tests/test_h2_06_templates.py::test_red_commit_whose_tests_pass_fails - AssertionError: assert 0 == 1
```
