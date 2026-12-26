# tooling Delta Specification

## ADDED Requirements

### Requirement: A dev push of a green PR tree skips the heavy jobs
`scripts/ci_push_gate.py` SHALL tell CI to skip the jobs `test` and `stack-smoke` only for a push to `dev` whose tree equals the tree of its second parent, where both jobs passed as GitHub Actions check runs. Every other case, error or doubt SHALL give a full run. A failed, cancelled or unfinished run of either job there SHALL also give a full run.

#### Scenario: Green merge commit
- **WHEN** a push to `dev` has the tree of its second parent and `test` and `stack-smoke` passed there
- **THEN** the run skips those two jobs and runs the rest
- **Slice:** S1
- **Tests:** `tests/test_ci_push_gate.py::test_dev_push_of_a_green_pr_tree_skips_the_heavy_jobs`, `tests/test_ci_push_gate.py::test_ci_skips_exactly_the_jobs_the_gate_checks`, `tests/test_ci_push_gate.py::test_the_reason_goes_to_stderr`

#### Scenario: Any other push or event
- **WHEN** the event is not a push to `dev`, the commit has no second parent, or the trees differ
- **THEN** the run is full
- **Slice:** S1
- **Tests:** `tests/test_ci_push_gate.py::test_other_events_and_branches_run_in_full_without_any_call`, `tests/test_ci_push_gate.py::test_missing_environment_runs_in_full`, `tests/test_ci_push_gate.py::test_a_push_that_is_not_an_up_to_date_merge_runs_in_full`

#### Scenario: No proof that the heavy jobs passed
- **WHEN** a job is missing, skipped, failed, cancelled, still running or from another app, also next to a passed run, or the API call fails, answers an odd shape or has more check runs than one page
- **THEN** the run is full
- **Slice:** S1
- **Tests:** `tests/test_ci_push_gate.py::test_a_head_without_green_heavy_jobs_runs_in_full`, `tests/test_ci_push_gate.py::test_a_failed_or_odd_api_answer_runs_in_full`
