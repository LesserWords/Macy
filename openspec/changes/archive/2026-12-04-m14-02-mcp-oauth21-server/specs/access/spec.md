## ADDED Requirements

### Requirement: OAuth 2.1 clients and SHA-256-hashed grants store
The system SHALL persist dynamically registered OAuth clients in `mcp_oauth_clients` and authorization/access/refresh grants in `mcp_oauth_grants` with workspace-scoped composite uniqueness `(workspace_id, id)` on grants, storing only SHA-256 hashes for authorization codes, access tokens, and refresh tokens, enforcing single-use code exchange, rotating refresh tokens, and revoking grants immediately (`ADR-038`).

#### Scenario: Single-use code exchange, refresh rotation, and tenant-scoped grant isolation
- **WHEN** an OAuth grant is issued for Workspace A, exchanged once for access + refresh tokens, rotated, and revoked
- **THEN** replaying the authorization code fails, the rotated refresh token invalidates the previous refresh token, `/revoke` returns subsequent `/mcp` calls to `401`, and the Workspace A access token cannot access Workspace B (`PERMISSION_DENIED`)
