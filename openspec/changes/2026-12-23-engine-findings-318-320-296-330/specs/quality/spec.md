# quality Delta Specification

## ADDED Requirements

### Requirement: A source that Macy did not fetch is a warning
An ingested document SHALL be stored as not fetched, with no invented date. Gate 2 SHALL warn about each cited one and SHALL name it. The freshness and fetched checks SHALL NOT fail because of it.

#### Scenario: Ingest
- **WHEN** a client ingests a document with no date
- **THEN** it is `not_fetched`, `unverified` and has no date
- **Slice:** S3
- **Tests:** `tests/test_ingest_status.py::test_ingested_doc_not_fetched`

#### Scenario: Gate 2
- **WHEN** a draft cites an ingested document
- **THEN** the report passes with a warning that names it
- **Slice:** S3
- **Tests:** `tests/test_ingest_status.py::test_gate2_warns_and_passes`, `tests/test_ingest_status.py::test_gate2_warning_does_not_change_the_verdict`, `tests/test_ingest_status.py::test_judge_cannot_raise_the_source_warning`
