# sources Delta Specification

## MODIFIED Requirements

### Requirement: Source registration and validation
The system SHALL validate feed URLs, site search domains, tier, role, and domain uniqueness across pack and workspace sources, display role descriptions in the admin UI, and allow admins to edit or disable the sources of their own workspace. The requirements "A workspace cannot change a shared source" and "A workspace switches a shared source for itself" apply to shared sources.

#### Scenario: Feed source URL must parse and fetch
- **WHEN** a feed source is added
- **THEN** the feed URL is fetched via safe HTTP and verified to parse, or saving fails
- **Slice:** S1
- **Tests:** `tests/test_services.py::test_save_source_and_list_sources_lifecycle_and_unique_domain`, `tests/test_services.py::test_save_source_validation_matrix`

#### Scenario: Site search source requires a valid domain
- **WHEN** a `site_search` source is saved without a valid domain
- **THEN** saving fails with a validation error naming the domain requirement
- **Slice:** S1
- **Tests:** `tests/test_services.py::test_save_source_validation_matrix`

#### Scenario: Tier and role are required and role descriptions are shown in UI
- **WHEN** a source is saved without a valid tier (`1`, `2`, or `3`) or role (`news`, `company`, `data`, `management`)
- **THEN** saving fails, and the Sources UI displays localized help text describing each role
- **Slice:** S1
- **Tests:** `tests/test_services.py::test_save_source_validation_matrix`

#### Scenario: Source can be disabled by the owner
- **WHEN** an admin disables a source of the own workspace in the Sources screen
- **THEN** the source's `enabled` flag is persisted as `false` so subsequent runs skip it
- **Slice:** S1
- **Tests:** `tests/test_shared_source_override.py::test_own_source_works_as_before`, `tests/test_research.py::test_collect_feed_and_site_search_f07_ac1`

#### Scenario: Duplicate domain in same scope is rejected
- **WHEN** a second source is added with a domain already registered in the same workspace, or in the same pack for shared sources
- **THEN** the second source is rejected by a unique index
- **Slice:** S1
- **Tests:** `tests/test_services.py::test_save_source_and_list_sources_lifecycle_and_unique_domain`, `tests/test_schema_constraints.py::test_sources_unique_per_scope`

## ADDED Requirements

### Requirement: A workspace cannot change a shared source
The system SHALL refuse every edit of a shared source (`workspace_id IS NULL`) from a workspace with a permission error. The stored row SHALL NOT change.

#### Scenario: Edit refused
- **WHEN** an admin of a workspace renames, re-points or retags a shared source, or sends `enabled` in an edit
- **THEN** the API answers `403 PERMISSION_DENIED` with a message that the source is shared, the stored row does not change, no feed is fetched and no event is written
- **Slice:** S1
- **Tests:** `tests/test_shared_source_override.py::test_admin_cannot_edit_a_shared_source`, `tests/test_shared_source_override.py::test_update_never_matches_a_shared_row`

#### Scenario: No delete
- **WHEN** an admin sends `DELETE` for a shared source
- **THEN** no route accepts it and the row stays
- **Slice:** S1
- **Tests:** `tests/test_shared_source_override.py::test_no_route_deletes_a_shared_source`

### Requirement: A workspace switches a shared source for itself
The on/off route SHALL store the choice of the acting workspace for a shared source of its industry pack. It SHALL NOT change the shared row or the view of another workspace.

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

#### Scenario: Two admins of one workspace at the same time
- **WHEN** two admins of A switch the same shared source at the same time, with or without a stored choice
- **THEN** the second switch waits for the first, and the `before` of each event is the value that the switch replaced
- **Slice:** S1
- **Tests:** `tests/test_shared_source_override.py::test_two_admins_of_a_workspace_switch_a_shared_source_at_the_same_time`

#### Scenario: Shared source of another pack
- **WHEN** an admin switches a shared source of an industry pack that the workspace does not use
- **THEN** the API answers that the source is not found, as for an unknown source, and no choice and no event are stored
- **Slice:** S1
- **Tests:** `tests/test_shared_source_override.py::test_a_shared_source_of_another_pack_cannot_be_switched`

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

#### Scenario: Home
- **WHEN** a shared source is off in A
- **THEN** the count of active sources on Home goes down in A and stays in B
- **Slice:** S1
- **Tests:** `tests/test_shared_source_override.py::test_home_counts_the_choice_of_the_workspace`

#### Scenario: Seed runs again
- **WHEN** the owner seeds the pack again
- **THEN** the choice of each workspace stays
- **Slice:** S1
- **Tests:** `tests/test_shared_source_override.py::test_a_new_seed_keeps_the_workspace_choice`

#### Scenario: Audit
- **WHEN** an admin switches a shared source
- **THEN** one `settings.changed` event in the acting workspace holds the values before and after, each with `"scope": "workspace"`, and the other workspace gets no event
- **Slice:** S1
- **Tests:** `tests/test_shared_source_override.py::test_switch_is_audited_in_the_acting_workspace`

#### Scenario: Editor or viewer
- **WHEN** an editor or a viewer switches or edits a shared source
- **THEN** the API answers `403` and nothing changes
- **Slice:** S1
- **Tests:** `tests/test_shared_source_override.py::test_editor_and_viewer_cannot_switch_or_edit`

#### Scenario: Admin of one workspace, viewer of another
- **WHEN** a user who is admin in A and viewer in B switches a shared source in each
- **THEN** B answers `403` and does not change, and the switch works in A
- **Slice:** S1
- **Tests:** `tests/test_shared_source_override.py::test_admin_of_one_workspace_who_views_another_switches_only_the_first`

#### Scenario: Own source
- **WHEN** an admin edits or switches a source of the own workspace
- **THEN** the stored row changes as before and no override is stored, and another workspace cannot reach it
- **Slice:** S1
- **Tests:** `tests/test_shared_source_override.py::test_own_source_works_as_before`
