# Proposal

**Plan Item:** `M13-02` — Magic Invite Links (`workspace_invites`), Capability-Gated Team UI & CLI Parity
**Issue:** #25
**Features:** `F01`, `F19`, `F22`
**ADRs:** `ADR-009`, `ADR-014`, `ADR-029`, `ADR-030`, `ADR-037`

## Why

`M13-01` introduced three-role workspace RBAC (`admin`, `editor`, `viewer`) and the opt-in `team-collab` capability, but adding non-technical marketing teammates still requires running CLI commands or direct database calls. Workspace admins need a 2-click browser and CLI flow to issue expiring single-use **Magic Invite Links**, manage member roles/removals safely, and let marketers join via Google OIDC or local password without exposing team menus in Solo Pocket installs.

## What Changes

- **`workspace_invites` PostgreSQL table:** Store SHA-256 `token_hash` (never raw token), `workspace_id`, `email`, `role` (`admin` / `editor` / `viewer`), `invited_by`, 7-day default `expires_at`, `accepted_at`, and `revoked_at` with tenant scoping and `app`/`readonly` grants.
- **Invite & member services (`engine/services.py`, `engine/db.py`):** Add `create_workspace_invite`, `list_workspace_invites`, `revoke_workspace_invite`, `inspect_workspace_invite`, `accept_workspace_invite` (atomic single-use redemption + optional local password setup + email match check), `list_workspace_members`, and `remove_workspace_member` (with last-admin protection).
- **Capability-gated surfaces (`engine/capabilities/builtins.py`, `engine/cli.py`, `app.py`, `locales/`):** Bind `ui_screens=("team",)` and `cli_commands=("invite",)` to `team-collab` so Solo Pocket hides **Team & Invites** by default; add `macy invite {create,list,revoke}`, bilingual `pt-BR`/`en-US` **Team & Invites** + `?invite=<token>` redemption UI, and offline Playwright E2E journey `J-TEAM`.

## Out of Scope

- `infra/compose.team.yaml` and Coolify/Dokploy runbook — scheduled next in `M13-03`.

## Capabilities

### New Capabilities
- None (extends `access`, `admin-ui`, `capabilities`, and `tooling`).

### Modified Capabilities
- `access`: Add single-use SHA-256-hashed `workspace_invites` lifecycle, email-verified atomic redemption, and last-admin-safe `remove_workspace_member`.
- `admin-ui`: Add bilingual (`pt-BR` / `en-US`) **Team & Invites** screen and `?invite=<token>` Magic Invite redemption view.
- `capabilities`: Bind `team` UI screen and `invite` CLI command to `team-collab` so Solo Pocket omits team UI clutter when disabled.
- `tooling`: Add `macy invite {create,list,revoke}` CLI subcommands.
