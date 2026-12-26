# research Delta Specification

## ADDED Requirements

### Requirement: The clean-up compares old ingested documents as not fetched
`macy dedupe-documents` SHALL compare a document of the older ingest as not fetched and unverified. A `published_at` within five minutes of its ingest time SHALL count as no date. A document with details, a source or a content hash SHALL keep its stored status in the comparison. The clean-up SHALL NOT drop a date that a caller gave (`F07`).

#### Scenario: Old copies
- **WHEN** an old copy differs from the kept one only by the old status and the ingest time
- **THEN** the two become one
- **Slice:** S2
- **Tests:** `tests/test_issue_349.py::test_two_old_rows_become_one`, `tests/test_issue_349.py::test_an_old_row_gives_way_to_a_new_ingest`

#### Scenario: A real date or a fetched page
- **WHEN** the removed copy has a real date, or Macy fetched it and the kept copy is an old ingest
- **THEN** both documents stay and the result names the reason
- **Slice:** S2
- **Tests:** `tests/test_issue_349.py::test_a_real_date_is_never_dropped`, `tests/test_issue_349.py::test_a_fetched_page_does_not_give_way_to_an_old_row`

### Requirement: The clean-up keeps the facts of each record
When one run has a usable research record for each copy, the clean-up SHALL skip the pair if the record that goes has a fact or a summary that the other does not. The dry run SHALL show the reason (`F07`).

#### Scenario: Other facts or another summary
- **WHEN** the two records differ in facts or summary
- **THEN** the dry run names the reason, and `--apply` keeps both documents and records
- **Slice:** S2
- **Tests:** `tests/test_issue_349.py::test_other_facts_of_one_run_are_kept`

#### Scenario: Nothing to lose
- **WHEN** the record that goes adds no fact and no summary
- **THEN** the documents become one
- **Slice:** S2
- **Tests:** `tests/test_issue_349.py::test_a_record_that_adds_nothing_is_merged`
