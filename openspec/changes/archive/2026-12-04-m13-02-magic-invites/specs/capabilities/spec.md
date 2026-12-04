# capabilities Delta Specification

## ADDED Requirements

### Requirement: Surface bindings for team-collab capability
`TeamCollabCapability` (`team-collab`) SHALL declare `ui_screens = ("team",)` and `cli_commands = ("invite",)` so workspaces with `team-collab` disabled omit the **Team & Invites** UI navigation item (`ADR-029`, `ADR-037`, `F22`).

#### Scenario: Disabling team-collab hides Team & Invites from Admin UI navigation
- **WHEN** `allowed_ui_screens()` or `filter_nav_labels()` evaluates a workspace without `team-collab` enabled
- **THEN** `"team"` is excluded from visible sidebar navigation and included once `team-collab` is enabled
