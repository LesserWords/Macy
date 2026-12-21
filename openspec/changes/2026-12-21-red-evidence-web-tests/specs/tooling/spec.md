# tooling Delta Specification

## ADDED Requirements

### Requirement: Red evidence covers web tests
The system SHALL run the web test files that a `test(red):` commit adds or changes, first with `tsc --noEmit` and then with Vitest, at that commit (`ADR-043`). A TypeScript error, a file that fails to load, a `TypeError`, a `ReferenceError` or a `SyntaxError` SHALL be no red evidence, and `red_evidence.py` SHALL name the file and the error. Any other failed web test SHALL count as red evidence.

#### Scenario: Web red test fails on an assertion
- **WHEN** a `test(red):` commit adds a Vitest test that fails on `expect`, and a later commit makes it pass
- **THEN** `red_evidence.py` accepts the PR; when the web test passes at the red commit, it fails
- **Slice:** S1
- **Tests:** `tests/test_h2_06_templates.py::test_red_commit_with_failing_web_assertion_passes`, `tests/test_h2_06_templates.py::test_red_commit_whose_web_tests_pass_fails`

#### Scenario: Web red test fails on a type or runtime error
- **WHEN** the web test of a `test(red):` commit has a TypeScript error, or fails on a `TypeError` or a `ReferenceError`
- **THEN** `red_evidence.py` exits non-zero and names the test file and the error
- **Slice:** S1
- **Tests:** `tests/test_h2_06_templates.py::test_red_commit_failing_web_test_on_a_type_or_runtime_error_fails`
