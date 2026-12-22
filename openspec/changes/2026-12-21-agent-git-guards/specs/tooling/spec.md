# tooling Delta Specification

## ADDED Requirements

### Requirement: Tests ignore an exported git repository
Tests that run git SHALL drop `GIT_DIR`, `GIT_WORK_TREE` and `GIT_INDEX_FILE`, and `red_evidence.py` SHALL run its tests without them, so that no test changes a repository it did not create.

#### Scenario: Tests run with an exported repository
- **WHEN** the git tests run with `GIT_DIR` set to another repository
- **THEN** they pass and that repository's config stays byte-identical
- **Slice:** S1
- **Tests:** `tests/test_git_env.py::test_git_tests_leave_an_exported_repository_alone`, `tests/test_git_env.py::test_red_evidence_test_run_gets_no_git_location`
