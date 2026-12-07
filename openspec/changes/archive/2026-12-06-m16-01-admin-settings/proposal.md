# Proposal

**Plan Item:** `M16-01` — Admin settings API, capability switchboard, Team & Invites
**Issue:** #28
**Features:** `F01`, `F19`, `F22`
**ADRs:** `ADR-029`, `ADR-036`, `ADR-037`, `ADR-042`

## Why

`M16-03` removes Streamlit. Studio has no screen to switch capabilities or to manage members and invites. Admins need both before the cutover.

## What Changes

- **Admin API (`engine/api/routes_admin.py`):** capabilities, invites, member roles, and member removal under `/api/v1/admin/*`. The routes add no role checks; each calls an admin-tier service in `ACTION_ROLES` (`H1-02`), and `ADR-042` checks the capability.
- **Members list:** `GET /api/v1/members` (read tier) with roles as `admin`, `editor`, or `viewer`.
- **Workspace Settings screen:** a capability switchboard (core is locked) that updates the navigation at once, and a Team section (when `team-collab` is on) with invite, role, remove, and revoke controls. `pt-BR` and `en-US`.

## Out of Scope

- Scheduler and strategy presets, Brand Voice chips and `.yaml`, Sources (next `M16-01` PR).
- Studio join page (`M16-02`). Invite links point to the current `?invite=` page.

## Capabilities

### New Capabilities
- None.

### Modified Capabilities
- `admin-ui`: Studio Workspace Settings with capability switchboard and Team & Invites.
