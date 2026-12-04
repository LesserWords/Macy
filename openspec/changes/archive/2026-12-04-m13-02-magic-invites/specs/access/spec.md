# access Delta Specification

## ADDED Requirements

### Requirement: Expiring single-use Magic Invite Links and safe member removal
The system SHALL allow workspace `admin`s (`owner`s) to create, list, and revoke 7-day expiring single-use workspace invitations stored solely as SHA-256 `token_hash` values in `workspace_invites`, redeem valid invitations atomically into `memberships` (with optional PBKDF2 password setup and strict email matching), and remove workspace members while refusing removal of the last remaining `admin` (`ADR-037`, `F01`).

#### Scenario: Admin creates invite and invited user redeems once with password
- **WHEN** an `admin` calls `create_workspace_invite` for `editor@example.com` (`role="editor"`) and the recipient calls `accept_workspace_invite` with the matching email and a valid password
- **THEN** only the SHA-256 hash is stored in `workspace_invites`, the user + `editor` membership + PBKDF2 password commit atomically with `accepted_at` stamped, and any second redemption attempt is rejected

#### Scenario: Expired, revoked, or mismatched-email invites and last-admin removal fail closed
- **WHEN** `accept_workspace_invite` is called with an expired token, a revoked token, or a non-matching email, or `remove_workspace_member` targets the sole remaining `admin`
- **THEN** the operation fails closed with `ValueError` or `PermissionError` without creating or deleting memberships
