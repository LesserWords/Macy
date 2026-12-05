# access Delta Specification

## ADDED Requirements

### Requirement: Revocable server-side Studio sessions
Studio SHALL store sessions server-side as hashes of opaque cookie values, SHALL end a session on sign-out, SHALL end every session of a user on password change, and SHALL NOT accept a cookie signed with `APP_ENCRYPTION_KEY` (`ADR-040`, `F01`).

#### Scenario: Sign-out
- **WHEN** a user signs out and the old cookie is sent again
- **THEN** `/api/v1/auth/me` returns `401`
- **Tests:** `tests/test_h1_06_sessions.py::test_logout_ends_the_session`

#### Scenario: Password change
- **WHEN** a user's password is set while a session is open
- **THEN** that session returns `401` on the next request
- **Tests:** `tests/test_h1_06_sessions.py::test_password_change_ends_existing_sessions`

#### Scenario: Forged cookie
- **WHEN** a cookie is HMAC-signed with `APP_ENCRYPTION_KEY`
- **THEN** Studio returns `401`
- **Tests:** `tests/test_h1_06_sessions.py::test_app_encryption_key_cannot_forge_a_session`

### Requirement: Secure cookies outside local environments
Studio SHALL set the `Secure` flag on session and CSRF cookies when `APP_ENV` is `staging`, `production`, or `prod` (`F19`).

#### Scenario: Production sign-in
- **WHEN** a user signs in with `APP_ENV=production`
- **THEN** both cookies carry `Secure`
- **Tests:** `tests/test_h1_06_sessions.py::test_session_cookies_are_secure_outside_local`

### Requirement: Token checks do not block the event loop
MCP Bearer verification and OAuth provider database calls SHALL run in a worker thread (`F21`).

#### Scenario: Bearer check
- **WHEN** `/mcp` receives a Bearer token
- **THEN** the PAT and OAuth verifiers run outside the event loop thread
- **Tests:** `tests/test_h1_06_sessions.py::test_mcp_bearer_verification_runs_off_the_event_loop`
