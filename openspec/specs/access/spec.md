# access Specification

## Purpose
Defines database schema, role permissions, multi-tenant isolation, and data integrity constraints for the Content Intelligence Engine data model.

## Requirements

### Requirement: Database-enforced tenant isolation
The schema SHALL enforce tenant isolation by requiring `workspace_id` on all tenant-scoped tables and using composite foreign keys `(workspace_id, id)` for child relationships.

#### Scenario: Cross-workspace foreign key reference is rejected
- **WHEN** an insert or update attempts to reference a record belonging to another workspace
- **THEN** PostgreSQL rejects the statement with a foreign key violation

#### Scenario: Queries are scoped by workspace
- **WHEN** data access queries in `engine/db.py` execute
- **THEN** every query includes `workspace_id` filtering, and a query executed for workspace A returns 0 records belonging to workspace B

### Requirement: Immutable event stream and database role permissions
The schema SHALL define database roles (`owner`, `app`, `retention`, `readonly`), prevent application code from directly modifying or deleting existing events, grant `retention` the privileges required to purge expired data across `events`, `llm_payloads`, `webhook_deliveries`, and `documents` (`extracted_text`, `text_purged_at`), and provide a controlled `SECURITY DEFINER` function for scrubbing personal data in `events.payload` during LGPD user anonymisation (`F20 AC7, AC8`, `ADR-024`).

#### Scenario: App role cannot update or delete events
- **WHEN** an UPDATE or DELETE statement executes on the `events` table under the `app` role
- **THEN** PostgreSQL raises a permission denied error

#### Scenario: Retention role can purge expired records but cannot delete usage_ledger or documents rows
- **WHEN** the `retention` role executes retention cleanup queries
- **THEN** it can delete expired `events`, `llm_payloads` (joining `usage_ledger`), and `webhook_deliveries`, and update `documents.extracted_text` / `documents.text_purged_at`, while `DELETE` on `documents` or `usage_ledger` is denied

### Requirement: Data invariants and uniqueness constraints
The schema SHALL enforce single active run per campaign (`runs_one_active`) and domain uniqueness per workspace (`UNIQUE NULLS NOT DISTINCT`).

#### Scenario: Second active run is rejected
- **WHEN** a second run with status `queued` or `running` is inserted for the same campaign
- **THEN** PostgreSQL rejects the insertion with a unique constraint violation

### Requirement: Google OIDC authentication and workspace membership check
The system SHALL authenticate users via Google OIDC and restrict access exclusively to users holding active membership in the target workspace.

#### Scenario: Member signs in and accesses workspace
- **WHEN** a user with active membership in the workspace signs in
- **THEN** their email is displayed and access to workspace data is granted

#### Scenario: Non-member user is refused access
- **WHEN** an authenticated user has no membership in the workspace
- **THEN** access is denied and no workspace data is rendered

### Requirement: CLI owner seeding
The system SHALL provide a CLI command `add-owner <workspace_slug> <email>` to provision workspace owners and log an audit event.

#### Scenario: Add owner CLI provisions membership and logs event
- **WHEN** `macy add-owner <workspace_slug> <email>` is executed
- **THEN** the user and membership records exist and a `membership.created` event is recorded

### Requirement: Fake identity login restricted to non-production
The system SHALL permit simulated test identity authentication during offline E2E and dev/test environments, but MUST reject it in production environments.

#### Scenario: Fake identity rejected in production
- **WHEN** a fake identity login is attempted while `APP_ENV=production` or `ENV=prod`
- **THEN** the request is rejected with an authentication error

### Requirement: CLI workspace provisioning
The system SHALL provide `services.create_workspace` and `macy create-workspace <slug>` so operators can provision a production or staging workspace with its industry pack and timezone without executing raw SQL.

#### Scenario: Create workspace CLI provisions workspace idempotently or rejects duplicates cleanly
- **WHEN** `macy create-workspace acme-demo --name "Acme Demo" --pack general` runs
- **THEN** the workspace row exists with slug `acme-demo` and the configured industry pack and timezone

### Requirement: Built-in local admin authentication with automatic OIDC switching
The system SHALL support `AUTH_MODE=local | oidc | auto`, storing nullable `users.password_hash` via non-blocking migration, verifying local passwords using PBKDF2-HMAC-SHA256 (`600,000` iterations, constant-time `hmac.compare_digest`) with brute-force rate limiting (`5` failed attempts per `15m`), and selecting local auth in `auto` mode whenever `GOOGLE_CLIENT_ID` is unset (`ADR-030`, `F22 AC5`).

#### Scenario: Local admin authenticates without Google OAuth credentials
- **WHEN** `AUTH_MODE=auto` with `GOOGLE_CLIENT_ID` unset and an existing workspace member submits valid email and password
- **THEN** PBKDF2-HMAC-SHA256 verification succeeds and grants authenticated workspace access without requiring Google Cloud OIDC configuration

#### Scenario: Repeated failed local login attempts trigger rate-limit lockout
- **WHEN** 5 consecutive invalid passwords are submitted for an email within 15 minutes
- **THEN** subsequent login attempts within the lockout window are rejected with a structured rate-limit error

### Requirement: Three-role workspace RBAC with backward-compatible owner normalization
The system SHALL support workspace membership roles `admin`, `editor`, and `viewer` alongside legacy `owner` (normalized to `admin`), enforce role-based authorization on all mutating services, provide `services.set_workspace_member_role` with `membership.role_updated` audit events, and prevent demoting the last remaining `admin`/`owner` of a workspace (`ADR-037`, `F01`).

#### Scenario: Admin provisions editor and viewer roles and protects last admin
- **WHEN** a workspace `admin` (or legacy `owner`) assigns `editor` or `viewer` roles via `services.set_workspace_member_role` and attempts to demote the sole remaining `admin`
- **THEN** valid role assignments persist in `memberships` with a `membership.role_updated` event, invalid role strings are rejected, and demoting the last `admin` fails closed with `ValueError`

#### Scenario: Editor and viewer roles fail closed on privileged mutations
- **WHEN** an `editor` invokes admin-only configuration services (`save_integration`, `apply_integration_preset`, `save_subscription`, `delete_subscription`, `save_campaign`, `set_enabled_capabilities`, `set_workspace_member_role`) or a `viewer` invokes any mutating or run-triggering service
- **THEN** `engine.services` rejects the call with `PermissionError` before mutating database state

### Requirement: Expiring single-use Magic Invite Links and safe member removal
The system SHALL allow workspace `admin`s (`owner`s) to create, list, and revoke 7-day expiring single-use workspace invitations stored solely as SHA-256 `token_hash` values in `workspace_invites`, redeem valid invitations atomically into `memberships` (with optional PBKDF2 password setup and strict email matching), and remove workspace members while refusing removal of the last remaining `admin` (`ADR-037`, `F01`).

#### Scenario: Admin creates invite and invited user redeems once with password
- **WHEN** an `admin` calls `create_workspace_invite` for `editor@example.com` (`role="editor"`) and the recipient calls `accept_workspace_invite` with the matching email and a valid password
- **THEN** only the SHA-256 hash is stored in `workspace_invites`, the user + `editor` membership + PBKDF2 password commit atomically with `accepted_at` stamped, and any second redemption attempt is rejected

#### Scenario: Expired, revoked, or mismatched-email invites and last-admin removal fail closed
- **WHEN** `accept_workspace_invite` is called with an expired token, a revoked token, or a non-matching email, or `remove_workspace_member` targets the sole remaining `admin`
- **THEN** the operation fails closed with `ValueError` or `PermissionError` without creating or deleting memberships

### Requirement: Google sign-in in the Studio API
The Studio API SHALL sign in an existing user with Google OpenID Connect (authorization code, PKCE `S256`, `state`, `nonce`). It SHALL open a session only when the ID token signature, issuer, audience, expiry, and nonce are valid, `email_verified` is true, and the email belongs to an existing user (`ADR-040`, `F01`).

#### Scenario: Existing user signs in with Google
- **WHEN** a user with an account completes Google sign-in
- **THEN** the API sets the session and CSRF cookies and redirects to `/studio/`, or to an allowed `/oauth/consent` link from `next`
- **Tests:** `tests/test_m15_05_google_sign_in.py::test_google_sign_in_opens_session`

#### Scenario: Invalid or unknown Google sign-in is refused
- **WHEN** the `state` does not match, the ID token is not valid, the email is not verified, or no user has the email
- **THEN** no session is set and the browser returns to `/studio/` with a sign-in error code
- **Tests:** `tests/test_m15_05_google_sign_in.py::test_google_sign_in_refuses_bad_flow`

#### Scenario: Sign-in screen shows Google only when configured
- **WHEN** `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, and a public origin are set
- **THEN** `/api/v1/auth/providers` reports Google and the sign-in screen shows **Continue with Google**; otherwise the start route returns 404
- **Tests:** `tests/test_m15_05_google_sign_in.py::test_google_provider_off_without_config`, `web/src/__tests__/SignIn.test.tsx`
