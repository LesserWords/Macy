# research Delta Specification

## ADDED Requirements

### Requirement: Clean-up of duplicate documents
`macy dedupe-documents` SHALL move research records and citations to one document for each canonical address, in one transaction for each workspace. It SHALL change nothing without `--apply`.

#### Scenario: Dry run and apply
- **WHEN** an operator runs it
- **THEN** only `--apply` changes rows and no citation is lost
- **Slice:** S5
- **Tests:** `tests/test_issue_330.py::test_merge_duplicate_documents`, `tests/test_issue_330.py::test_cli_dedupe_documents_is_a_dry_run`

#### Scenario: Two ideas in one run
- **WHEN** both copies have an idea in one run
- **THEN** both documents stay and the result names the skip
- **Slice:** S5
- **Tests:** `tests/test_issue_330.py::test_merge_two_copies_of_one_run`, `tests/test_issue_330.py::test_merge_keeps_the_only_usable_copy`
