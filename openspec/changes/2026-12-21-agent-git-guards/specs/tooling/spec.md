# tooling Delta Specification

## ADDED Requirements

### Requirement: Tests ignore an exported git repository
Tests that run git SHALL drop `GIT_DIR`, `GIT_WORK_TREE` and `GIT_INDEX_FILE`, and `red_evidence.py` SHALL run its tests without them, so that no test changes a repository it did not create.

#### Scenario: Tests run with an exported repository
- **WHEN** the git tests run with `GIT_DIR` set to another repository
- **THEN** they pass and that repository's config stays byte-identical
- **Slice:** S1
- **Tests:** `tests/test_git_env.py::test_git_tests_leave_an_exported_repository_alone`, `tests/test_git_env.py::test_red_evidence_test_run_gets_no_git_location`

### Requirement: The gate refuses an exported git location
`scripts/check.sh` SHALL stop with exit status `2` before its first step when `GIT_DIR` or `GIT_WORK_TREE` is set, and SHALL name the variable to unset.

#### Scenario: Git location exported
- **WHEN** `check.sh` runs with `GIT_DIR` or `GIT_WORK_TREE` set
- **THEN** it exits `2` and names the variable
- **Slice:** S2
- **Tests:** `tests/test_check_sh.py::test_gate_refuses_an_exported_git_location`

### Requirement: A merge into dev closes the named issues
`scripts/close_merged_issues.py <pr>` SHALL close each open issue that the body of a PR merged into `dev` names with `Closes #n`, with a comment that names the PR. It SHALL take only issue numbers from the body.

#### Scenario: Merged PR
- **WHEN** the script runs for a PR merged into `dev` whose body names open issues
- **THEN** it closes those issues and no other number
- **Slice:** S3
- **Tests:** `tests/test_close_merged_issues.py::test_merged_dev_pr_closes_its_open_issues`, `tests/test_close_merged_issues.py::test_only_plain_closing_lines_name_issues`, `tests/test_close_merged_issues.py::test_unknown_number_does_not_stop_the_rest`

#### Scenario: PR not merged into dev
- **WHEN** the PR is open or merged into another branch
- **THEN** the script closes nothing and exits non-zero
- **Slice:** S3
- **Tests:** `tests/test_close_merged_issues.py::test_other_prs_close_nothing`
