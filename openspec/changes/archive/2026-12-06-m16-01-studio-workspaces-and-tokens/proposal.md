# Proposal

**Plan Item:** `M16-01` — Workspace switcher, safe role default, Connect AI token list
**Issue:** #28
**Features:** `F01`, `F19`, `F21`
**ADRs:** `ADR-036`, `ADR-037`, `ADR-038`

## Why

The `M15` exit review found three Studio gaps:

- Studio always opens the first workspace. A member of two workspaces cannot switch.
- An unknown role shows admin navigation. The safe default is `viewer`.
- Connect AI can create a personal token but cannot list or revoke one. Streamlit can, and `M16-03` removes Streamlit.

## What Changes

- **API:** `/api/v1/auth/me` and `/api/v1/auth/login` return each workspace role as `admin`, `editor`, or `viewer` (`owner` becomes `admin`).
- **Workspace switcher:** The sidebar shows a workspace list when the user has more than one. A switch reloads Home, Drafts, and Content Ideas.
- **Role default:** Studio treats any role other than `admin` or `editor` as `viewer`.
- **Token list:** The Connect AI drawer lists the caller's active personal tokens. **Revoke** ends a token at once.

## Out of Scope

- Admin settings API and screens (next `M16-01` PR).

## Capabilities

### New Capabilities
- None.

### Modified Capabilities
- `admin-ui`: Studio workspace switcher, safe role default, and personal token list.
