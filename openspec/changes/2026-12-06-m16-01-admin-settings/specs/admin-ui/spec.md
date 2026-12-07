# admin-ui Delta Specification

## ADDED Requirements

### Requirement: Studio admin settings API is admin-only through the action policy
The Studio API SHALL serve workspace settings under `/api/v1/admin/*`, SHALL call only admin-tier services from the action policy table for those routes, and SHALL add no route-level role checks (`ADR-037`, `H1-02`).

#### Scenario: Editor and viewer are refused every admin route
- **WHEN** an `editor` or `viewer` calls any `/api/v1/admin/*` route
- **THEN** the API returns `403` with code `PERMISSION_DENIED`, and a new admin route without a guard case fails the contract test
- **Tests:** `tests/test_m16_01_admin_api.py::test_admin_routes_refuse_editor_and_viewer`

### Requirement: Studio Workspace Settings switchboard and Team & Invites
Studio SHALL let an admin switch optional capabilities on or off with `core-compliance` locked on, SHALL update the navigation without a restart, and SHALL let the admin invite, revoke invites, change member roles, and remove members while `team-collab` is on (`ADR-029`, `ADR-042`, `F19`).

#### Scenario: Switching a capability updates navigation at once
- **WHEN** an admin turns `seo-audit` on or off in Workspace Settings
- **THEN** the next Home load reports the new capability list and the sidebar shows or hides **Site & SEO Health**; an unknown capability is refused with `400`
- **Tests:** `tests/test_m16_01_admin_api.py::test_capability_switchboard_updates_navigation_live`, `web/src/__tests__/AdminSettings.test.tsx`

#### Scenario: Admin manages team members and invites
- **WHEN** an admin with `team-collab` on sends an invite, revokes it, changes a member role, or removes a member
- **THEN** Studio shows the invite link once and the members list shows the new roles; the Team section is hidden while `team-collab` is off
- **Tests:** `tests/test_m16_01_admin_api.py::test_admin_manages_team_and_invites`, `web/src/__tests__/AdminSettings.test.tsx`
