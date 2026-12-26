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

### Requirement: Change requests can name one passage
Draft Studio SHALL let an editor send a `change_request` scoped to one passage: a finding's quote or text selected in the reading view. The request SHALL carry `passage {text, occurrence}` and the prompt input SHALL hold that quote. When the saved body no longer holds the passage, Studio SHALL refuse to preview or run until the user chooses a passage again or the whole draft (#200).

#### Scenario: Change a chosen passage
- **WHEN** an editor selects a sentence in the reading view and clicks **Change selected text**
- **THEN** Send to AI opens on **Make a change I describe** with that passage, and the preview and run payloads carry it
- **Slice:** S10
- **Tests:** `web/src/__tests__/DraftStudio.test.tsx`, `web/src/__tests__/SendToAI.test.tsx`, `web/src/__tests__/anchors.test.ts`, `tests/e2e/test_marketing_studio_e2e.py::test_j_studio_m18_06_passage_picker`
