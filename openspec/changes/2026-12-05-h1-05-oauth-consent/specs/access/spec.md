# access Delta Specification

## ADDED Requirements

### Requirement: Session-based OAuth consent with client identity
The OAuth consent page SHALL require a Studio session and a matching CSRF token, SHALL NOT ask for a password, SHALL show the client name and the redirect host, SHALL refuse framing, and SHALL return a plain `400` page for an unknown request or workspace (`ADR-040`, `F21`).

#### Scenario: Signed-out user
- **WHEN** a user without a Studio session opens `/oauth/consent?request_id=R`
- **THEN** Studio redirects to `/studio/?next=/oauth/consent?request_id=R` and a POST issues no code

#### Scenario: Client transparency
- **WHEN** a signed-in user opens the consent page
- **THEN** the page shows the client name and redirect host, has no password field, and sends `X-Frame-Options: DENY`

#### Scenario: Google-only user
- **WHEN** a user with no password and a Studio session approves with a valid CSRF token
- **THEN** Studio redirects to the client with a single-use code

### Requirement: Refresh token replay revokes the grant
The authorization server SHALL revoke the whole grant when a client presents a refresh token that was already rotated (`ADR-038`, `F21`).

#### Scenario: Replay after rotation
- **WHEN** a client refreshes with token T1, gets T2, then presents T1 again
- **THEN** the request fails, T2 fails, and the access token from T2 is no longer valid
