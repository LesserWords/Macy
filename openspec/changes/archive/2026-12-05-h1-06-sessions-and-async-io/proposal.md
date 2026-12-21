# Proposal

**Plan Item:** `H1-06` — Session & Async I/O Hardening
**Issue:** #38
**Features:** `F01`, `F19`, `F21`
**ADRs:** `ADR-036`, `ADR-040`

## Why

Studio sessions were HMAC-signed cookies. They could not be ended before expiry, sign-out only cleared the browser cookie, the signing key could fall back to `APP_ENCRYPTION_KEY`, and cookies had no `Secure` flag. MCP Bearer checks and OAuth provider calls ran blocking database I/O on the event loop.

## What Changes

- `user_sessions` table (migration `20261205000002`): opaque `macy_sess_…` cookie, SHA-256 hash stored, 24 h expiry. Nothing is signed, so no key is shared.
- `services.create_user_session`, `resolve_user_session`, `end_user_session`. Sign-out ends the session. `set_local_password` ends every session of that user.
- Session and CSRF cookies set `Secure` when `APP_ENV` is `staging`, `production`, or `prod`.
- `BearerAuthASGIMiddleware` and `MacyOAuthProvider` run every services call in a worker thread.
- `H2-04` harness scans `user_sessions`; new proof kind `sign-in`.

## Out of Scope

- Google OIDC in `engine/api/` (ADR-040 item; not in the `H1-06` plan).

## Capabilities

### New Capabilities
- None.

### Modified Capabilities
- `access`: Studio sessions are server-side and revocable; cookies are `Secure` outside local environments.
