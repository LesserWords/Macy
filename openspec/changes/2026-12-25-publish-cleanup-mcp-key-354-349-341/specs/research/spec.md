# research Delta Specification

## ADDED Requirements

### Requirement: The clean-up compares old ingested documents as not fetched
`macy dedupe-documents` SHALL compare a document of the older ingest as not fetched and unverified. Its `published_at` SHALL count as no date when it is within five minutes of its ingest time, also when a caller gave it; the clean-up SHALL NOT drop any other date. A document with details, a source or a content hash SHALL keep its stored status in the comparison (`F07`).

#### Scenario: Old copies
- **WHEN** an old copy differs from the kept one only by the old status and the ingest time
- **THEN** the two become one
- **Slice:** S2
- **Tests:** `tests/test_issue_349.py::test_two_old_rows_become_one`, `tests/test_issue_349.py::test_an_old_row_gives_way_to_a_new_ingest`

#### Scenario: No copy has the canonical address
- **WHEN** only one of two old copies has a date that is not the ingest time
- **THEN** that copy stays, in any row order
- **Slice:** S2
- **Tests:** `tests/test_issue_349.py::test_the_dated_copy_stays_in_any_order`

#### Scenario: A real date or a fetched page
- **WHEN** the removed copy has a date that is not its ingest time and the kept copy does not, or Macy fetched it and the kept copy is an old ingest
- **THEN** both documents stay and the result names the reason
- **Slice:** S2
- **Tests:** `tests/test_issue_349.py::test_a_real_date_is_never_dropped`, `tests/test_issue_349.py::test_a_fetched_page_does_not_give_way_to_an_old_row`

### Requirement: The clean-up keeps the facts of each record
When one run has a usable research record for each copy, the clean-up SHALL skip the pair if the record that goes has a fact, an entity or a summary that the other does not. The dry run SHALL show the reason (`F07`).

#### Scenario: Other facts, entities or summary
- **WHEN** the two records differ in facts, entities or summary
- **THEN** the dry run names the reason, and `--apply` keeps both documents and records
- **Slice:** S2
- **Tests:** `tests/test_issue_349.py::test_other_facts_of_one_run_are_kept`

#### Scenario: Nothing to lose
- **WHEN** the record that goes adds no fact, entity or summary
- **THEN** the documents become one
- **Slice:** S2
- **Tests:** `tests/test_issue_349.py::test_a_record_that_adds_nothing_is_merged`
