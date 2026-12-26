# F01 — Access, workspaces, Google sign-in & workspace RBAC

**Status:** Done (`M0-04`, `M0-05`, `M1-01`, `M4-07` `.env`-driven OIDC, `M7-02` local PBKDF2 auth, `M7-01` switchboard, `M13-01` 3-role RBAC & `M13-02` Magic Invites delivered; `H1-01` invite redemption hardening, `H1-02` central action policy) · **Milestone:** M0, M1, M7, M13 · **Plan items:** M0-04, M0-05, M1-01, M7-01, M7-02, M13-01, M13-02, H1-01, H1-02 · **ADRs:** 009, 013, 014, 029, 030, 037 · **OpenSpec capability:** `access`

> **Reference:** [ADR-009](../adr/ADR-009-multi-workspace-foundations.md) · [ADR-013](../adr/ADR-013-auth-and-approver.md) · [ADR-030](../adr/ADR-030-pocket-single-container-and-local-auth.md) · [ADR-037](../adr/ADR-037-team-rbac-and-magic-invites.md) · [M13 Plan](../plans/M13.md)

## User story
As a workspace owner, I sign in with Google and only see and act on my workspace's data.

## Scope
- In:
  - `workspaces`, `users` and `memberships` tables;
  - Google OIDC login;
  - membership check in every service;
  - `cli.py add-owner`.
- Out: roles other than `owner`, invitations by email, SSO other than Google.

## Acceptance criteria
- **AC1** WHEN a Google user whose email has a membership signs in, THEN they see their workspace and their email is shown.
- **AC2** WHEN a Google user without a membership signs in, THEN access is refused and no workspace data is rendered.
- **AC3** WHEN any service is called by a user who isn't a member of the target workspace, THEN it raises `Forbidden` and writes nothing.
- **AC4** WHEN two workspaces exist, THEN no query run on behalf of workspace A returns rows from workspace B.
- **AC5** WHEN `cli.py add-owner <workspace> <email>` runs, THEN the user and the membership exist, and a `membership.created` event is logged.
- **AC6** WHEN `ENV=prod`, THEN the fake-identity test login is refused.
- **AC7 (`M13-01`, `ADR-037`)** WHEN a workspace `admin` (`owner`) assigns `admin`, `editor`, or `viewer` roles via `services.set_workspace_member_role`, THEN the role persists with a `membership.role_updated` event, demoting the last `admin` is refused, `editor` is blocked from secrets/caps/webhooks, and `viewer` is restricted to read-only access.
- **AC8 (`M13-02`, `ADR-037`)** WHEN a workspace `admin` creates a Magic Invite Link (`workspace_invites`), THEN only the SHA-256 `token_hash` is persisted, the invited user redeems `?invite=<token>` once into `memberships` (with optional PBKDF2 password setup), and replay/expiry/revocation/last-admin removal fail closed.
- **AC9 (`H1-01`, `ADR-037`)** WHEN an invite targets an email that already has a user, THEN redemption requires that user's current password or a matching signed-in session, never changes the stored credentials, keeps the higher of the existing and invited role, and the UI opens a session only after authentication.
- **AC11 (`M15-05`, `ADR-040`)** WHEN Google is configured and an existing user finishes **Continue with Google** in Studio, THEN the API opens the same revocable session as password sign-in only after it checks `state`, PKCE, the ID token signature, issuer, audience, expiry, nonce, and `email_verified`. An unknown email gets no session and no account.
- **AC12 (`M16-02`, `ADR-037`, `H1-01`)** WHEN Google verifies the invited email during **Continue with Google** from a Studio invite link, THEN Macy redeems the invite with that verified email (creating the account when none exists) and opens a session; a different Google email gets *invite_failed* and no membership.
- **AC13 (`ADR-030`)** WHEN first-boot setup, an invite for a new account, or `macy init` sets a password, THEN the password has 12 to 256 characters and is not blank, otherwise nothing is written and the API answers `400 PASSWORD_LENGTH`. Studio shows the rule next to the field. A password set before this rule keeps working for sign-in and invites.
- **AC10 (`H1-02`, `ADR-037`)** WHEN a member calls any public workspace service (UI, CLI, or MCP), THEN the service checks the caller role against `ACTION_ROLES` before it does work, `viewer` receives `PermissionError` on every write or spend action, and brand and source writes accept only `admin`.
- **AC14 (`ADR-030`)** WHEN a password sign-in fails, THEN the answer and the password check cost are the same for an unknown email, an account without a password and a wrong password. The API closes its database connection before the password check.
- **AC15 (`ADR-036`)** WHEN the API refuses a request, THEN a 422 names each field, the reason and the error type only. A 400 for a brand profile names the field or the position and holds no submitted value. A 400 for app settings holds no secret, no full address, and no user part, path or query of it. It can name the host, the port or the app. Other rules can quote the value, such as the workspace slug and a spend cap. A route that reads a body larger than 2 MiB answers 413. A text with a NUL character gets 400 when a route would store it or look it up. Both bundled Caddyfiles have the same limit.

## Data
`workspaces`, `users` (incl. `ui_locale`), `memberships`, `events`

## Interfaces
- `services.current_user()`
- `services.require_member(workspace_id)`
- `cli add-owner`

## Tests
| Seam | Test | E2E |
|---|---|---|
| services | Forbidden for non-members on every service (parametrised) | — |
| db | Tenant-scoping test (every query filters by `workspace_id`; a second workspace sees 0 rows) | — |
| UI | Sign in as member / non-member | **J0** |

## Dependencies
M0-03 (Compose + DB), M0-04 (schema)
