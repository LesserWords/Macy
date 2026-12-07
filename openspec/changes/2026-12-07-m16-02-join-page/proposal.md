# Proposal

**Plan Item:** `M16-02` — Studio join page
**Issue:** #28
**Features:** `F01`, `F19`
**ADRs:** `ADR-036`, `ADR-037`, `ADR-040`

## Why

Invite links open the Streamlit invite view today. `M16-03` removes Streamlit, so Studio needs its own join page with the `H1-01` rules.

## What Changes

- **API:** `POST /api/v1/auth/invite` shows the workspace, email, and role for a pending invite token. `POST /api/v1/auth/invite/accept` redeems it through `services.accept_workspace_invite`: a signed-in invitee joins at once (CSRF checked); a signed-out caller gives a password (new account: sets it; existing account: must match); a missing password returns `400` and the invite stays pending. Success opens a session for the invitee.
- **Google:** `GET /api/v1/auth/google/start?invite=` carries the token in the flow cookie; the callback redeems the invite with the verified Google email, so an invited email needs no account first.
- **Join page:** Studio opens it for any `?invite=` link (`/studio/?invite=` now, `/?invite=` after `M16-03`, the same link Streamlit used). `pt-BR` and `en-US`.

## Out of Scope

- A separate `/join` path: the `?invite=` query keeps every link sent before the cutover working.

## Capabilities

### New Capabilities
- None.

### Modified Capabilities
- `admin-ui`: Studio join page.
