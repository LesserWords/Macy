## ADDED Requirements

### Requirement: Per-user MCP personal access tokens with SHA-256 storage
The system SHALL store per-user MCP tokens in `user_mcp_tokens` with workspace-scoped composite uniqueness `(workspace_id, id)`, storing only the SHA-256 `token_hash` and `token_prefix`, returning the plaintext `macy_pat_...` token once on creation, recording `mcp_token.created` / `mcp_token.revoked` events, and enforcing tenant-scoped listing and revocation (`ADR-038`).

#### Scenario: Token creation, tenant-scoped revocation, and instant invalidation
- **WHEN** `create_user_mcp_token()` issues a `macy_pat_...` token for a workspace member and `revoke_user_mcp_token()` revokes it
- **THEN** only `token_hash` is persisted, the raw token is returned once, cross-workspace list/revoke attempts fail, and verification returns `None` immediately after revocation or membership removal
