# access Delta Specification

## ADDED Requirements

### Requirement: Revocable server-side Studio sessions
Studio SHALL store sessions server-side as hashes of opaque cookie values, SHALL end a session on sign-out, SHALL end every session of a user on password change, and SHALL NOT accept a cookie signed with `APP_ENCRYPTION_KEY` (`ADR-040`, `F01`).

#### Scenario: Sign-out
- **WHEN** a user signs out and the old cookie is sent again
- **THEN** `/api/v1/auth/me` returns `401`

#### Scenario: Password change
- **WHEN** a user's password is set while a session is open
- **THEN** that session returns `401` on the next request

#### Scenario: Forged cookie
- **WHEN** a cookie is HMAC-signed with `APP_ENCRYPTION_KEY`
- **THEN** Studio returns `401`

### Requirement: Secure cookies outside local environments
Studio SHALL set the `Secure` flag on session and CSRF cookies when `APP_ENV` is `staging`, `production`, or `prod` (`F19`).

#### Scenario: Production sign-in
- **WHEN** a user signs in with `APP_ENV=production`
- **THEN** both cookies carry `Secure`

### Requirement: Token checks do not block the event loop
MCP Bearer verification and OAuth provider database calls SHALL run in a worker thread (`F21`).

#### Scenario: Bearer check
- **WHEN** `/mcp` receives a Bearer token
- **THEN** the PAT and OAuth verifiers run outside the event loop thread
