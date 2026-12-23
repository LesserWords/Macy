## ADDED Requirements

### Requirement: A run reads the sources of the workspace's pack
A run SHALL collect from the workspace's own enabled sources and the enabled shared sources of the workspace's industry pack, and from no other pack (`F07`).

#### Scenario: Two packs are seeded
- **WHEN** a run starts for a workspace of pack A on an instance that also holds sources of pack B
- **THEN** the run fetches no source of pack B
- **Slice:** S1
- **Tests:** `tests/test_issue_291_run_sources.py::test_run_fetches_no_source_of_another_pack`, `tests/test_issue_291_run_sources.py::test_one_mode_collection_skips_other_packs`, `tests/test_issue_291_run_sources.py::test_collection_for_an_unknown_workspace_is_refused`

#### Scenario: The run set equals the Settings set
- **WHEN** a run collects
- **THEN** the sources it reads are the enabled sources that Settings lists for that workspace
- **Slice:** S1
- **Tests:** `tests/test_issue_291_run_sources.py::test_run_reads_the_enabled_sources_settings_lists`

#### Scenario: A run resolves no source
- **WHEN** a run finds no enabled source
- **THEN** the log holds a warning that names the pack and says to seed it only if it was never seeded
- **Slice:** S1
- **Tests:** `tests/test_issue_291_run_sources.py::test_a_run_with_no_sources_logs_a_warning`

### Requirement: A source edit keeps a concurrent switch-off
A source edit that omits `enabled` or `topics` SHALL take them, and the audit `before`, from the row locked in the write transaction (`F04`).

#### Scenario: A source is switched off during an edit
- **WHEN** an admin switches a source off while another edit of it fetches the feed
- **THEN** the source stays off and the edit event's `before` shows it off
- **Slice:** S3
- **Tests:** `tests/test_issue_287_locked_before.py::test_source_switched_off_during_an_edit_stays_off`, `tests/test_issue_287_locked_before.py::test_source_deleted_during_an_edit_is_refused`, `tests/test_issue_287_locked_before.py::test_a_document_is_stored_while_a_source_edit_holds_its_row`
