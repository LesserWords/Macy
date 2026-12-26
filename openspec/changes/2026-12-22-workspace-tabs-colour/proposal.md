# Proposal

**Plan Item:** none — issue #274
**Features:** `F19`, `F01`
**ADRs:** `ADR-009`, `ADR-037`, `ADR-044`

## Why

A member with many workspaces switches them often. One `<select>` hides the list, every workspace looks the same, and Studio forgets the last one on reload. This invites work in the wrong workspace.

## What Changes

- Studio shows one tab per workspace in the top bar, instead of the `<select>`.
- An admin sets or clears a colour per workspace in Workspace Settings.
- `GET /api/v1/auth/me` returns the colour of each workspace.
- The active workspace colour marks the top bar on every screen.
- Studio opens the workspace that the member used last on this browser.

## Out of Scope

- A shared settings screen, the workspace in the URL, drag-to-reorder, logos, a dark theme.
- Any change to tenancy, roles, or what a member can see.

## Capabilities

### Modified Capabilities
- `admin-ui`: workspace tabs, workspace colour, and the remembered workspace.
