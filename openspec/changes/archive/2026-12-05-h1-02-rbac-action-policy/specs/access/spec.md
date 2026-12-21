# access Delta Specification

## ADDED Requirements

### Requirement: Central action policy authorizes every workspace service before work
The system SHALL map every public workspace service to exactly one set of allowed roles in a single action policy table, SHALL authorize the acting member against that table before validation, I/O, or spend, and SHALL reject roles outside the table with `PermissionError` (`ADR-037`, `F01`).

#### Scenario: Viewer is denied every write and spend action
- **WHEN** a `viewer` calls any workspace service whose policy omits `viewer`, directly or through an MCP personal access token
- **THEN** the call fails with `PermissionError` (MCP: `PERMISSION_DENIED`) before any database write, model call, or HTTP fetch
- **Tests:** `tests/test_h1_02_rbac_action_policy.py::test_roles_are_denied_every_action_outside_their_policy`, `tests/test_h1_02_rbac_action_policy.py::test_viewer_token_cannot_import_draft_over_mcp`

#### Scenario: Editor keeps daily work but not admin settings
- **WHEN** an `editor` calls research, scoring, brief, draft, import, audit, or gate services
- **THEN** authorization passes; **WHEN** the `editor` calls brand, source, integration, webhook, campaign, capability, or member services **THEN** the call fails with `PermissionError`
- **Tests:** `tests/test_h1_02_rbac_action_policy.py::test_viewer_is_read_only_and_editor_keeps_daily_work`, `tests/test_h1_02_rbac_action_policy.py::test_editor_is_not_denied_its_write_actions`

#### Scenario: New services cannot skip the policy
- **WHEN** a public service that takes `workspace_id` and an acting user has no entry in the action policy table
- **THEN** the contract test fails
- **Tests:** `tests/test_h1_02_rbac_action_policy.py::test_every_workspace_action_has_exactly_one_policy_entry`
