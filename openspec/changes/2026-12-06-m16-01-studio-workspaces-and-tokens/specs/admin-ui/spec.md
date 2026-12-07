# admin-ui Delta Specification

## ADDED Requirements

### Requirement: Studio workspace switcher with a safe role default
The Studio SHALL let a member of more than one workspace switch the active workspace, SHALL receive workspace roles from the API only as `admin`, `editor`, or `viewer`, and SHALL show `viewer` navigation for any other role (`F01`, `F19`, `ADR-037`).

#### Scenario: Member of two workspaces switches in Studio
- **WHEN** a user who belongs to two workspaces signs in to Studio and picks the second workspace in the sidebar
- **THEN** Studio loads Home, Drafts, and Content Ideas for that workspace and shows the navigation for the user's role there
- **Tests:** `tests/test_m16_01_studio_workspaces.py::test_me_lists_every_workspace_with_normalized_roles`, `web/src/__tests__/WorkspaceSwitcher.test.tsx`

#### Scenario: Unknown role gets viewer navigation
- **WHEN** a workspace role is missing or is not `admin` or `editor`
- **THEN** Studio hides admin-only navigation such as Settings
- **Tests:** `tests/test_m16_01_studio_workspaces.py::test_me_lists_every_workspace_with_normalized_roles`, `web/src/__tests__/WorkspaceSwitcher.test.tsx`

### Requirement: Connect AI lists and revokes personal tokens
The Connect AI drawer SHALL list the caller's active personal MCP tokens for the workspace and SHALL revoke a token at once when the user selects **Revoke** (`F21`, `ADR-038`).

#### Scenario: Revoke ends a token at once
- **WHEN** a user revokes a personal token in the Connect AI drawer
- **THEN** the token leaves the list and the next MCP call with it fails with `401`
- **Tests:** `tests/test_m16_01_studio_workspaces.py::test_studio_lists_and_revokes_personal_tokens`, `tests/e2e/test_marketing_studio_e2e.py::test_j_studio_team_editor_and_solo_pocket`, `web/src/__tests__/ConnectAI.test.tsx`
