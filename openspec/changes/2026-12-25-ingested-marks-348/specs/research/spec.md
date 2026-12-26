# research Delta Specification

## ADDED Requirements

### Requirement: An operator corrects the marks of old ingested documents
`macy correct-ingested-documents --apply` SHALL set `not_fetched` and `unverified` on each document that an ingest before #296 wrote last, also when the document has a source or a content hash. It SHALL empty `published_at` only when that date is within five minutes of the ingest time. A document with details SHALL NOT change. Without `--apply` the command SHALL list the documents, name those with a source or a hash, and change nothing (`F07`).

#### Scenario: Old ingested document
- **WHEN** the operator applies the correction two times
- **THEN** the first run changes only the two marks and an invented date, and the second run changes nothing
- **Slice:** S1
- **Tests:** `tests/test_issue_348.py::test_an_old_row_is_corrected_once`

#### Scenario: Gate 2 after the correction
- **WHEN** a draft that cites a corrected document is evaluated
- **THEN** the report has the `minor` warning `sources_checked_by_macy` with the address
- **Slice:** S1
- **Tests:** `tests/test_issue_348.py::test_gate2_warns_about_a_corrected_source`

#### Scenario: Other documents
- **WHEN** the operator corrects one workspace
- **THEN** a fetched document that an old ingest replaced changes, and documents that Macy fetched last, new ingested documents and documents of other workspaces do not change
- **Slice:** S1
- **Tests:** `tests/test_issue_348.py::test_only_old_ingested_rows_of_the_workspace_change`, `tests/test_issue_348.py::test_an_unknown_workspace_is_refused`

#### Scenario: Dry run
- **WHEN** the operator runs the command without `--apply`
- **THEN** it prints each document and what happens to its date, and writes nothing
- **Slice:** S1
- **Tests:** `tests/test_issue_348.py::test_cli_lists_first_and_writes_with_apply`

#### Scenario: Before the clean-up of duplicates
- **WHEN** the correction runs before `macy dedupe-documents`
- **THEN** the list of copies shows the corrected marks, and two old copies still merge
- **Slice:** S1
- **Tests:** `tests/test_issue_348.py::test_the_merge_list_shows_the_corrected_marks`
