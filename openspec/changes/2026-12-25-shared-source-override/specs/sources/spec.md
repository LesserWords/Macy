# sources Delta Specification

## ADDED Requirements

### Requirement: A workspace cannot change a shared source
The system SHALL refuse every edit of a shared source (`workspace_id IS NULL`) from a workspace with a permission error. The stored row SHALL NOT change.

#### Scenario: Edit refused
- **WHEN** an admin of a workspace renames, re-points or retags a shared source, or sends `enabled` in an edit
- **THEN** the API answers `403 PERMISSION_DENIED`, the stored row does not change, no feed is fetched and no event is written
- **Slice:** S1
- **Tests:** `tests/test_shared_source_override.py::test_admin_cannot_edit_a_shared_source`, `tests/test_shared_source_override.py::test_update_never_matches_a_shared_row`

#### Scenario: No delete
- **WHEN** an admin sends `DELETE` for a shared source
- **THEN** no route accepts it and the row stays
- **Slice:** S1
- **Tests:** `tests/test_shared_source_override.py::test_no_route_deletes_a_shared_source`

### Requirement: A workspace switches a shared source for itself
The on/off route SHALL store the choice of the acting workspace for a shared source. It SHALL NOT change the shared row or the view of another workspace.

#### Scenario: Off in one workspace
- **WHEN** an admin of workspace A switches a shared source off
- **THEN** it is off in the list of A and on in the list of B, and the shared row does not change
- **Slice:** S1
- **Tests:** `tests/test_shared_source_override.py::test_switch_off_applies_to_one_workspace`

#### Scenario: Two workspaces at the same time
- **WHEN** B switches a shared source while a switch of A is not yet committed
- **THEN** B does not wait for A, and each workspace has its own choice
- **Slice:** S1
- **Tests:** `tests/test_shared_source_override.py::test_two_workspaces_switch_a_shared_source_at_the_same_time`

#### Scenario: Run and source check
- **WHEN** a shared source is off in A and on in B
- **THEN** a run and **Check all** of A skip it, and a run and **Check all** of B read it
- **Slice:** S1
- **Tests:** `tests/test_shared_source_override.py::test_run_and_check_follow_the_workspace_choice`

#### Scenario: Brief evidence search
- **WHEN** a shared `data` source is off in A and on in B
- **THEN** a new evidence search for a brief of A skips it, and one of B reads it
- **Slice:** S1
- **Tests:** `tests/test_shared_source_override.py::test_brief_evidence_search_uses_the_choice_of_each_workspace`

#### Scenario: Shared row already off
- **WHEN** the shared row is off and no workspace has made a choice
- **THEN** it is off for each workspace, and an admin can switch it on for one workspace only
- **Slice:** S1
- **Tests:** `tests/test_shared_source_override.py::test_a_source_off_for_everyone_can_be_on_for_one_workspace`

#### Scenario: Seed runs again
- **WHEN** the owner seeds the pack again
- **THEN** the choice of each workspace stays
- **Slice:** S1
- **Tests:** `tests/test_shared_source_override.py::test_a_new_seed_keeps_the_workspace_choice`

#### Scenario: Audit
- **WHEN** an admin switches a shared source
- **THEN** one `settings.changed` event in the acting workspace holds the values before and after, and the other workspace gets no event
- **Slice:** S1
- **Tests:** `tests/test_shared_source_override.py::test_switch_is_audited_in_the_acting_workspace`

#### Scenario: Editor or viewer
- **WHEN** an editor or a viewer switches or edits a shared source
- **THEN** the API answers `403` and nothing changes
- **Slice:** S1
- **Tests:** `tests/test_shared_source_override.py::test_editor_and_viewer_cannot_switch_or_edit`

#### Scenario: Own source
- **WHEN** an admin edits or switches a source of the own workspace
- **THEN** the stored row changes as before and no override is stored, and another workspace cannot reach it
- **Slice:** S1
- **Tests:** `tests/test_shared_source_override.py::test_own_source_works_as_before`
