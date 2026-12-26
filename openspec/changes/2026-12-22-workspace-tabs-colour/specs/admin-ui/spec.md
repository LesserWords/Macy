## MODIFIED Requirements

### Requirement: Studio workspace switcher with a safe role default
The Studio SHALL let a member of more than one workspace switch the active workspace with one tab per workspace in the top bar, SHALL receive workspace roles from the API only as `admin`, `editor`, or `viewer`, and SHALL show `viewer` navigation for any other role (`F01`, `F19`, `ADR-037`).

#### Scenario: Member of two workspaces switches in Studio
- **WHEN** a user who belongs to two or more workspaces signs in to Studio and clicks another workspace tab
- **THEN** Studio loads Home, Drafts, and Content Ideas for that workspace and shows the navigation for the user's role there; a member of one workspace sees no tabs
- **Slice:** S1
- **Tests:** `tests/test_m16_01_studio_workspaces.py::test_me_lists_every_workspace_with_normalized_roles`, `web/src/__tests__/WorkspaceSwitcher.test.tsx`, `tests/e2e/test_marketing_studio_e2e.py::test_j_studio_workspace_tabs`

#### Scenario: Unknown role gets viewer navigation
- **WHEN** a workspace role is missing or is not `admin` or `editor`
- **THEN** Studio hides admin-only navigation such as Settings
- **Tests:** `tests/test_m16_01_studio_workspaces.py::test_me_lists_every_workspace_with_normalized_roles`, `web/src/__tests__/WorkspaceSwitcher.test.tsx`

## ADDED Requirements

### Requirement: Studio workspace colour
Studio SHALL let an `admin` set or clear a workspace colour through an admin-tier service, SHALL return it in `GET /api/v1/auth/me`, and SHALL mark the top bar with the open workspace colour. `macy_list_workspaces` SHALL carry it too. A workspace with no colour SHALL get a stable default. Colour SHALL NOT be the only signal (`ADR-037`, `ADR-044`).

#### Scenario: Admin sets and clears the workspace colour
- **WHEN** an admin saves a palette or custom colour in Workspace Settings, then saves **Default**
- **THEN** `GET /api/v1/auth/me` returns that colour and then `null`, and each change records `settings.changed` with the colour before and after
- **Slice:** S1
- **Tests:** `tests/test_workspace_color.py::test_admin_sets_and_clears_workspace_color`, `tests/test_workspace_color.py::test_workspace_color_change_is_audited_with_before_and_after`, `tests/test_workspace_color.py::test_two_saves_at_once_record_the_colour_each_one_replaced`, `tests/test_workspace_color.py::test_workspace_color_is_not_written_when_the_audit_event_fails`, `web/src/__tests__/WorkspaceColor.test.tsx`

#### Scenario: The workspace list carries the colour
- **WHEN** an authenticated actor lists workspaces, in Studio or through `macy_list_workspaces`
- **THEN** each row has `color`, the saved `#rrggbb` or `null`
- **Slice:** S1
- **Tests:** `tests/test_workspace_color.py::test_admin_sets_and_clears_workspace_color`, `tests/test_mcp_server.py::test_mock_mode_initializes_demo_store`, `tests/test_mcp_auth.py::test_services_list_accessible_workspaces_and_caps`

#### Scenario: Editor and viewer cannot change the colour
- **WHEN** an `editor`, a `viewer`, or an admin of another workspace sends the change
- **THEN** the API answers `403` `PERMISSION_DENIED` and the colour does not change
- **Slice:** S1
- **Tests:** `tests/test_workspace_color.py::test_editor_and_viewer_are_refused_workspace_color`, `tests/test_workspace_color.py::test_workspace_color_stays_in_its_workspace`

#### Scenario: Invalid colour is refused
- **WHEN** an admin sends a value that is not `#rrggbb`, or a body without `color`
- **THEN** the API answers `400`, or `422` without `color`, and the colour does not change
- **Slice:** S1
- **Tests:** `tests/test_workspace_color.py::test_invalid_workspace_color_is_refused`, `web/src/__tests__/WorkspaceColor.test.tsx`

#### Scenario: The open workspace is marked on every screen
- **WHEN** a member with two or more workspaces opens any screen
- **THEN** the top bar and the open tab carry that workspace colour, or its stable default, next to its name
- **Slice:** S1
- **Tests:** `web/src/__tests__/WorkspaceSwitcher.test.tsx`, `web/src/__tests__/WorkspaceMemory.test.tsx`, `tests/e2e/test_marketing_studio_e2e.py::test_j_studio_workspace_tabs`

### Requirement: Studio remembers the last workspace
Studio SHALL open the workspace that the member used last on this browser when the member still belongs to it, and SHALL never show data of one workspace under another workspace's tab (`F01`, `ADR-009`).

#### Scenario: Reload keeps the workspace
- **WHEN** a member switches to another workspace and reloads or signs in again
- **THEN** Studio opens that workspace, or the first one when the member no longer belongs to it, and drops a late response of the workspace left behind
- **Slice:** S1
- **Tests:** `web/src/__tests__/WorkspaceMemory.test.tsx`, `tests/e2e/test_marketing_studio_e2e.py::test_j_studio_workspace_tabs`

#### Scenario: Opening and failed workspace
- **WHEN** the chosen workspace is still loading, or it cannot load
- **THEN** Studio shows that it is opening, or that it could not open with a way to try again, and shows no empty counts or run action; when only part of it loads, Studio keeps the desk, says so and offers the retry
- **Slice:** S1
- **Tests:** `web/src/__tests__/WorkspaceMemory.test.tsx`, `tests/e2e/test_marketing_studio_e2e.py::test_j_studio_workspace_tabs`
