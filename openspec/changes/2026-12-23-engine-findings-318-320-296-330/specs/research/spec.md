# research Delta Specification

## ADDED Requirements

### Requirement: Clean-up of duplicate documents
`macy dedupe-documents` SHALL move research records and citations to one document for each canonical address, in one transaction for each workspace. It SHALL change nothing without `--apply`. It SHALL skip a copy that holds text, details, a status or a date that the kept copy does not, and addresses that differ after `#`.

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

#### Scenario: The removed copy holds more
- **WHEN** the kept copy would lose text, a status or a date, or the addresses differ after `#`
- **THEN** both documents stay and the result names the reason
- **Slice:** S5
- **Tests:** `tests/test_issue_330.py::test_merge_skips_when_the_kept_copy_holds_less`, `tests/test_issue_330.py::test_merge_keeps_pages_that_differ_after_the_hash`
