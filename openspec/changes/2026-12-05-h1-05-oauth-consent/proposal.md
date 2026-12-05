# Proposal

**Plan Item:** `H1-05` — OAuth Consent Hardening
**Issue:** #38 (security details in a private advisory)
**Features:** `F01`, `F21`
**ADRs:** `ADR-038`, `ADR-040`

## Why

The OAuth consent page asked for an email and password, did not show which app asked or where the code goes, could be framed, and returned `500` on some wrong input. Google-only users could not approve. A replayed refresh token was refused but did not end the grant. `ADR-040` §3 says consent uses the Studio session and shows the client name and redirect host.

## What Changes

- `engine/api/consent.py`: Studio serves `/oauth/consent`. It needs a Studio session (signed-out users go to `/studio/?next=…` and come back), a double-submit CSRF token, and shows the client name and redirect host. Responses send `X-Frame-Options: DENY` and `frame-ancestors 'none'`. Errors return a plain `400` page.
- `services.approve_oauth_consent` takes the session `user_id`, not a password. New `services.get_oauth_consent_request`.
- Refresh replay: rotation keeps `previous_refresh_hash` (migration `20261205000001`). Presenting it revokes the grant.
- SPA: after sign-in, `safeNext` returns to the consent path (only `/oauth/consent?request_id=…`).
- `docs/MCP.md` troubleshooting rows.

## Out of Scope

- Server-side sessions, `Secure` cookies, and Google OIDC in `engine/api/` (`H1-06`).

## Capabilities

### New Capabilities
- None.

### Modified Capabilities
- `access`: OAuth consent uses the Studio session, shows client identity, and replayed refresh tokens revoke the grant.
