# writing Delta Specification

## ADDED Requirements

### Requirement: AI actions run and save on the latest revision only
`run_ai_action` SHALL refuse a draft that is not the latest revision of its brief before any LLM call. A save of an AI result whose guarded `UPDATE` matches no row SHALL fail with `DraftChanged` (`409 DRAFT_CHANGED`) and write nothing (#205).

#### Scenario: Older revision
- **WHEN** an editor runs an integrated AI action on an older revision whose status is still editable
- **THEN** the run is refused before any LLM call and no `usage_ledger` row is written
- **Slice:** S3
- **Tests:** `tests/test_m18_06_ai_actions_integrated.py::test_run_refuses_an_older_revision`

#### Scenario: Save between the read and the write
- **WHEN** another session saves the body after the edit reads the draft and before the guarded `UPDATE`
- **THEN** the edit fails with `DraftChanged` and the AI result is not saved
- **Slice:** S3
- **Tests:** `tests/test_m18_06_ai_actions_integrated.py::test_save_race_after_the_read_is_a_conflict`, `tests/test_m18_06_ai_proposals.py::test_accept_maps_a_missed_update_to_conflict`
