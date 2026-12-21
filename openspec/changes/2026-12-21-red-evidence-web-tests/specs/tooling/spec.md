# tooling Delta Specification

## MODIFIED Requirements

### Requirement: Red-commit evidence is verified before merge
A PR that adds or changes a `test_*.py` file or a web test file (`web/src/**/*.test.*`, `web/src/**/*.spec.*`) SHALL hold a `test(red):` commit whose added or changed test files fail (pytest exit `1`, or a failed Vitest test) at that commit, and CI job `red-evidence` SHALL fail otherwise, unless a commit carries the trailer `Red-Evidence: not-applicable (<reason>)` (`ADR-043`, `F20`).

#### Scenario: Red commit with failing new tests
- **WHEN** the PR holds a `test(red):` commit whose new tests fail at that commit
- **THEN** the `red-evidence` check passes
- **Tests:** `tests/test_h2_06_templates.py::test_red_commit_with_failing_new_tests_passes`

#### Scenario: No red commit
- **WHEN** the PR changes test files and holds no `test(red):` commit and no exemption trailer
- **THEN** the `red-evidence` check fails
- **Tests:** `tests/test_h2_06_templates.py::test_missing_red_commit_fails`

#### Scenario: Web-only PR without a red commit
- **WHEN** the PR changes only a web test file and holds no `test(red):` commit and no exemption trailer
- **THEN** the `red-evidence` check fails
- **Slice:** S1
- **Tests:** `tests/test_h2_06_templates.py::test_web_only_pr_without_red_commit_fails`

#### Scenario: Red commit whose tests pass
- **WHEN** the only `test(red):` commit holds tests that pass at that commit
- **THEN** the `red-evidence` check fails
- **Tests:** `tests/test_h2_06_templates.py::test_red_commit_whose_tests_pass_fails`

#### Scenario: No test changes
- **WHEN** the PR changes no test file
- **THEN** the `red-evidence` check passes without a red commit
- **Tests:** `tests/test_h2_06_templates.py::test_pr_without_test_changes_needs_no_red_commit`

## ADDED Requirements

### Requirement: Red evidence covers web tests
The system SHALL run the web test files that a `test(red):` commit adds or changes, first with `tsc --noEmit` and then with Vitest, at that commit (`ADR-043`). A TypeScript error, a file that fails to load (for example a top-level throw), a `TypeError`, a `ReferenceError` or a `SyntaxError` SHALL be no red evidence, and `red_evidence.py` SHALL name the file and the error. Any other failed web test SHALL count as red evidence.

#### Scenario: Web red test fails on an assertion
- **WHEN** a `test(red):` commit adds a Vitest test that fails on `expect`, and a later commit makes it pass
- **THEN** `red_evidence.py` accepts the PR; when the web test passes at the red commit, it fails
- **Slice:** S1
- **Tests:** `tests/test_h2_06_templates.py::test_red_commit_with_failing_web_assertion_passes`, `tests/test_h2_06_templates.py::test_red_commit_whose_web_tests_pass_fails`

#### Scenario: Web red test fails on a type or runtime error
- **WHEN** the web test of a `test(red):` commit has a TypeScript error, fails to load, or fails on a `TypeError`, `ReferenceError` or `SyntaxError`
- **THEN** `red_evidence.py` exits non-zero and names the test file and the error
- **Slice:** S1
- **Tests:** `tests/test_h2_06_templates.py::test_red_commit_failing_web_test_on_a_type_or_runtime_error_fails`
