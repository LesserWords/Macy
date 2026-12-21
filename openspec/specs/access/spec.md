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

### Requirement: Invite redemption authenticates existing accounts and never lowers roles
The system SHALL require proof of identity before `accept_workspace_invite` grants a membership to an email that already belongs to a user, SHALL NOT change an existing user's credentials during redemption, SHALL keep the higher of the existing and invited role, and SHALL report whether the caller authenticated so user interfaces open sessions only after authentication (`ADR-037`, `F01`).

#### Scenario: Existing account without valid proof fails closed
- **WHEN** `accept_workspace_invite` targets an email that already has a user and the caller supplies neither a matching `authenticated_email` nor that user's current password
- **THEN** the call fails with `PermissionError`, the user's stored password hash is unchanged, and no membership is created
- **Tests:** `tests/test_h1_01_invite_redemption_auth.py::test_existing_account_without_proof_keeps_credentials`

#### Scenario: Existing account with valid proof joins without credential change
- **WHEN** the caller supplies the user's current password or an `authenticated_email` equal to the invited email
- **THEN** the membership is created with `authenticated=True`, `accepted_at` is stamped, and the stored password hash is unchanged
- **Tests:** `tests/test_h1_01_invite_redemption_auth.py::test_existing_account_with_valid_proof_joins_without_credential_change`

#### Scenario: Redemption never demotes an existing member
- **WHEN** an existing `admin` or `editor` of the workspace redeems an invite for a lower role
- **THEN** the membership keeps the existing higher role
- **Tests:** `tests/test_h1_01_invite_redemption_auth.py::test_redemption_never_demotes_existing_member`

#### Scenario: New account still redeems with or without a password
- **WHEN** the invited email has no user and the caller supplies a password
- **THEN** the user is created with that password and `authenticated=True`; without a password the user is created with `authenticated=False`
- **Tests:** `tests/test_h1_01_invite_redemption_auth.py::test_new_account_redeems_with_or_without_password`

### Requirement: Central action policy authorizes every workspace service before work
The system SHALL map every public workspace service to exactly one set of allowed roles in a single action policy table, SHALL authorize the acting member against that table before validation, I/O, or spend, and SHALL reject roles outside the table with `PermissionError` (`ADR-037`, `F01`).

#### Scenario: Viewer is denied every write and spend action
- **WHEN** a `viewer` calls any workspace service whose policy omits `viewer`, directly or through an MCP personal access token
- **THEN** the call fails with `PermissionError` (MCP: `PERMISSION_DENIED`) before any database write, model call, or HTTP fetch
- **Tests:** `tests/test_h1_02_rbac_action_policy.py::test_roles_are_denied_every_action_outside_their_policy`, `tests/test_h1_02_rbac_action_policy.py::test_viewer_token_cannot_import_draft_over_mcp`

#### Scenario: Editor keeps daily work but not admin settings
- **WHEN** an `editor` calls research, scoring, brief, draft, import, audit, or gate services
- **THEN** authorization passes; **WHEN** the `editor` calls brand, source, integration, webhook, campaign, capability, or member services **THEN** the call fails with `PermissionError`
- **Tests:** `tests/test_h1_02_rbac_action_policy.py::test_viewer_is_read_only_and_editor_keeps_daily_work`, `tests/test_h1_02_rbac_action_policy.py::test_editor_is_not_denied_its_write_actions`

#### Scenario: New services cannot skip the policy
- **WHEN** a public service that takes `workspace_id` and an acting user has no entry in the action policy table
- **THEN** the contract test fails
- **Tests:** `tests/test_h1_02_rbac_action_policy.py::test_every_workspace_action_has_exactly_one_policy_entry`

### Requirement: Session-based OAuth consent with client identity
The OAuth consent page SHALL require a Studio session and a matching CSRF token, SHALL NOT ask for a password, SHALL show the client name and the redirect host, SHALL refuse framing, and SHALL return a plain `400` page for an unknown request or workspace (`ADR-040`, `F21`).

#### Scenario: Signed-out user
- **WHEN** a user without a Studio session opens `/oauth/consent?request_id=R`
- **THEN** Studio redirects to `/studio/?next=/oauth/consent?request_id=R` and a POST issues no code
- **Tests:** `tests/test_h1_05_oauth_consent.py::test_consent_without_session_sends_user_to_sign_in`

#### Scenario: Client transparency
- **WHEN** a signed-in user opens the consent page
- **THEN** the page shows the client name and redirect host, has no password field, and sends `X-Frame-Options: DENY`
- **Tests:** `tests/test_h1_05_oauth_consent.py::test_consent_shows_client_name_and_redirect_host`

#### Scenario: Google-only user
- **WHEN** a user with no password and a Studio session approves with a valid CSRF token
- **THEN** Studio redirects to the client with a single-use code
- **Tests:** `tests/test_h1_05_oauth_consent.py::test_google_only_user_approves_with_studio_session`

### Requirement: Refresh token replay revokes the grant
The authorization server SHALL revoke the whole grant when a client presents a refresh token that was already rotated (`ADR-038`, `F21`).

#### Scenario: Replay after rotation
- **WHEN** a client refreshes with token T1, gets T2, then presents T1 again
- **THEN** the request fails, T2 fails, and the access token from T2 is no longer valid
- **Tests:** `tests/test_h1_05_oauth_consent.py::test_refresh_token_replay_revokes_the_grant`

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

### Requirement: Abuse-case contracts for tenant isolation and credential writers
The test suite SHALL deny every public workspace service to a member of another workspace before any work, and SHALL fail when a service that writes a password hash, token, invite, or OAuth grant has no proof kind in `CREDENTIAL_WRITERS` (`ADR-037`, `F01`, `F21`).

#### Scenario: Cross-tenant call
- **WHEN** the owner of workspace A calls any workspace action with workspace B's ID
- **THEN** the service raises `PermissionError`
- **Tests:** `tests/contracts/test_abuse_cases.py::test_member_of_a_cannot_act_on_workspace_b`

#### Scenario: New credential writer
- **WHEN** a new public service writes to a credential table and is not in `CREDENTIAL_WRITERS`
- **THEN** `test_every_credential_writer_is_classified` fails and names it
- **Tests:** `tests/contracts/test_abuse_cases.py::test_every_credential_writer_is_classified`

#### Scenario: Wrong secret
- **WHEN** a secret-proof writer gets a wrong token or password
- **THEN** it does not succeed
- **Tests:** `tests/contracts/test_abuse_cases.py::test_secret_writers_reject_a_wrong_secret`
