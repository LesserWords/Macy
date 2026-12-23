## ADDED Requirements

### Requirement: A run records the pack content it used
Each new run SHALL store a hash of the workspace's industry pack, the format packs, and the prompts (`F18`). When the hash cannot be computed, the run SHALL be created with the pack version `unavailable`.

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

#### Scenario: Same content at another path
- **WHEN** the same packs and prompts are installed at another path
- **THEN** the pack version is the same
- **Slice:** S3
- **Tests:** `tests/test_review_pack_version_and_format.py::test_the_pack_version_does_not_depend_on_the_install_path`

#### Scenario: Industry pack from the stored snapshot
- **WHEN** the industry pack does not load from a directory and the workspace holds a snapshot of it
- **THEN** the pack version includes the snapshot
- **Slice:** S3
- **Tests:** `tests/test_review_pack_version_and_format.py::test_snapshot_only_packs_give_different_versions`, `tests/test_review_pack_version_and_format.py::test_a_broken_pack_folder_leaves_the_snapshot_in_the_version`

#### Scenario: A pack that cannot be read
- **WHEN** a file of the industry pack is wrong or cannot be read
- **THEN** the run is still created
- **Slice:** S3
- **Tests:** `tests/test_review2_301_303.py::test_an_industry_pack_that_cannot_be_read_does_not_block_the_version`

#### Scenario: Stray files and line endings
- **WHEN** a pack folder holds editor files or uses other line endings
- **THEN** the pack version is the same
- **Slice:** S3
- **Tests:** `tests/test_review2_301_303.py::test_the_pack_version_ignores_stray_files_and_line_endings`
