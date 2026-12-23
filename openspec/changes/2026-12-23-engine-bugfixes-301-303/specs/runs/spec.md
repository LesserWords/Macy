## ADDED Requirements

### Requirement: A run records the pack content it used
Each new run SHALL store a hash of the workspace's industry pack, the format packs, and the prompts (`F18`).

#### Scenario: A pack file changes between two runs
- **WHEN** a file of the industry pack or of a format pack changes between two runs
- **THEN** the two runs store different pack versions
- **Slice:** S3
- **Tests:** `tests/test_issue_303_pack_version.py::test_runs_before_and_after_a_pack_change_store_different_versions`, `tests/test_issue_303_pack_version.py::test_a_format_pack_change_changes_the_run_version`

#### Scenario: Ad-hoc run
- **WHEN** an import or ingest creates an ad-hoc run
- **THEN** it stores the same kind of pack version as a scheduled run
- **Slice:** S3
- **Tests:** `tests/test_issue_303_pack_version.py::test_an_ad_hoc_run_records_the_pack_version`
