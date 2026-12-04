# access Delta Specification

## ADDED Requirements

### Requirement: Three-role workspace RBAC with backward-compatible owner normalization
The system SHALL support workspace membership roles `admin`, `editor`, and `viewer` alongside legacy `owner` (normalized to `admin`), enforce role-based authorization on all mutating services, provide `services.set_workspace_member_role` with `membership.role_updated` audit events, and prevent demoting the last remaining `admin`/`owner` of a workspace (`ADR-037`, `F01`).

#### Scenario: Admin provisions editor and viewer roles and protects last admin
- **WHEN** a workspace `admin` (or legacy `owner`) assigns `editor` or `viewer` roles via `services.set_workspace_member_role` and attempts to demote the sole remaining `admin`
- **THEN** valid role assignments persist in `memberships` with a `membership.role_updated` event, invalid role strings are rejected, and demoting the last `admin` fails closed with `ValueError`

#### Scenario: Editor and viewer roles fail closed on privileged mutations
- **WHEN** an `editor` invokes admin-only configuration services (`save_integration`, `apply_integration_preset`, `save_subscription`, `delete_subscription`, `save_campaign`, `set_enabled_capabilities`, `set_workspace_member_role`) or a `viewer` invokes any mutating or run-triggering service
- **THEN** `engine.services` rejects the call with `PermissionError` before mutating database state
