# tooling Delta Specification

## ADDED Requirements

### Requirement: Red-commit evidence is verified before merge
A PR that adds or changes a `test_*.py` file SHALL hold a `test(red):` commit whose added or changed test files fail (pytest exit `1`) at that commit, and CI job `red-evidence` SHALL fail otherwise, unless a commit carries the trailer `Red-Evidence: not-applicable (<reason>)` (`ADR-043`, `F20`).

#### Scenario: Red commit with failing new tests
- **WHEN** the PR holds a `test(red):` commit whose new tests fail at that commit
- **THEN** the `red-evidence` check passes
- **Tests:** `tests/test_h2_06_templates.py::test_red_commit_with_failing_new_tests_passes`

#### Scenario: No red commit
- **WHEN** the PR changes test files and holds no `test(red):` commit and no exemption trailer
- **THEN** the `red-evidence` check fails
- **Tests:** `tests/test_h2_06_templates.py::test_missing_red_commit_fails`

#### Scenario: Red commit whose tests pass
- **WHEN** the only `test(red):` commit holds tests that pass at that commit
- **THEN** the `red-evidence` check fails
- **Tests:** `tests/test_h2_06_templates.py::test_red_commit_whose_tests_pass_fails`

#### Scenario: No test changes
- **WHEN** the PR changes no test file
- **THEN** the `red-evidence` check passes without a red commit
- **Tests:** `tests/test_h2_06_templates.py::test_pr_without_test_changes_needs_no_red_commit`

### Requirement: Trust-boundary PRs carry a threat model and milestones end with a review
The PR templates SHALL hold a "Threat model / abuse cases" section that asks for `/security-review`, and every milestone exit gate in `H1`, `H2`, and `M15`–`M17` SHALL hold an architecture and security exit review item (`ADR-019`, `F20`).

#### Scenario: Template section present
- **WHEN** a PR template lacks the "Threat model / abuse cases" section or the `/security-review` step
- **THEN** the template test fails
- **Tests:** `tests/test_h2_06_templates.py::test_pr_templates_have_threat_model_section`

#### Scenario: Exit gate without review
- **WHEN** a milestone exit gate lacks the "Architecture + security exit review" item
- **THEN** the exit-review test fails
- **Tests:** `tests/test_h2_06_templates.py::test_every_exit_gate_has_architecture_and_security_review`
