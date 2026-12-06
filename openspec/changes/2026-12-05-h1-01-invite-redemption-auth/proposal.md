# Proposal

**Plan Item:** `H1-01` — Invite Redemption Authenticates Existing Accounts
**Issue:** #38
**Features:** `F01`, `F19`, `F22`
**ADRs:** `ADR-030`, `ADR-037`

## Why

`accept_workspace_invite` treats the invite token as proof of identity. When the invited email already belongs to a user, redemption can replace that user's local password, and the Streamlit invite view then opens a session as that user. An invite token must grant a membership. It must not grant control of an existing account.

## What Changes

- **Existing accounts prove identity:** Redemption for an email that already has a user requires a verified sign-in for that email (`authenticated_email`) or that user's current password. Redemption never changes an existing user's credentials.
- **New accounts unchanged:** Redemption for a new email still creates the user and sets the chosen password.
- **No demotion:** Redemption keeps the higher of the existing role and the invited role.
- **UI session only after authentication:** `accept_workspace_invite` returns `authenticated`; the Streamlit invite view opens a local session only when it is `True`.

## Out of Scope

- Google OIDC sign-in inside `engine/api/` (`H1-03`, ADR-040).
- Role checks on other services (`H1-02`).

## Capabilities

### New Capabilities
- None.

### Modified Capabilities
- `access`: Invite redemption authenticates existing accounts and never lowers an existing role.
