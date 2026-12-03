# ADR-037: Team RBAC (`admin` / `editor` / `viewer`), Delegable Approvals & Magic Invite Links

**Status:** Proposed · **Date:** 2026-12-03 · **Deciders:** Product owner
**Related:** features `F01`, `F10`, `F15`, `F17`, `F19`, `ADR-009`, `ADR-013`, `ADR-030` · PRD §6

## Context
[ADR-013](ADR-013-auth-and-approver.md) restricted Gate 1 (`decide_topic`) and Gate 2 (`decide_draft` / `publish_draft`) approvals strictly to `campaign.created_by` and provisioned users exclusively via CLI (`macy add-owner <slug> <email>`).

For an unsupervised marketing team, this creates two operational blockers:
1. If an engineer configures the initial workspace and campaign, marketing editors cannot approve ideas or publish drafts.
2. Adding or removing a marketer requires SSH/CLI access instead of a 2-click browser invitation.
3. Marketers should not accidentally view encrypted API keys, break webhooks, or raise monthly USD spend caps.

## Options considered
| Option | Complexity | Cost | Fit |
|---|---|---|---|
| **A. Three-role workspace RBAC (`admin` / `editor` / `viewer`) + DB-backed 7-day Magic Invite Links** (chosen) | Low–Medium | \$0 | Works cleanly with existing Google OIDC and Pocket PBKDF2 local auth; zero external vendor lock-in |
| B. External Identity & Org SaaS (Clerk / Auth0) | Medium | Per-MAU SaaS fee | Polished, but adds external dependency and recurring cost for a small marketing team |
| C. Make every marketer a workspace `owner` via CLI | Very Low | \$0 | Exposes secrets, spend caps, and webhooks; still requires CLI onboarding |

## Decision
Option **A**.
- **Roles (`memberships.role`):** Support `admin` (alias/upgrade of legacy `owner`), `editor`, and `viewer`:
  - **`admin`:** Full workspace control (Integrations, Spend Caps, Webhooks, Team Invites/Removal, Brand Rules, Campaigns, Approvals, Publish).
  - **`editor`:** Daily marketing operations (Run research, Gate 1 topic decisions, Brief/Draft creation & edits, Gate 2 draft decisions, Publish, SEO/GEO audits, personal MCP tokens). Denied access to integration secrets, webhook secrets, spend cap mutations, and team management.
  - **`viewer`:** Read-only access to Dashboard/Home, Weekly Report, Drafts, and SEO/GEO Audits.
- **Delegable Approvals:** Any workspace `admin` or `editor` may execute Gate 1 (`decide_topic`), Gate 2 (`decide_draft`), and `publish_draft`; `decided_by` remains recorded in the database and `events` audit trail.
- **Magic Invite Links (`workspace_invites` table):** `admin` generates a single-use, 7-day expiring SHA-256-hashed invite token bound to `(workspace_id, email, role)`. Accepting the link authenticates via Google OIDC or sets a local PBKDF2 password and creates the membership atomically.

## Consequences
- Easier: Tech lead deploys once, invites the marketing lead as `admin` (or marketers as `editor`), and steps back completely.
- Harder: Requires a backward-compatible DB migration (`owner` treated as `admin`, new `workspace_invites` table) and updated RBAC assertions in `tests/test_tenant_scoping.py`.

## Revisit when
The organization requires SAML SSO, SCIM directory sync, or per-campaign fine-grained approval chains.

## Action items
- [ ] `M13-01` — Migration + `engine/services.py` RBAC (`admin`/`editor`/`viewer`), delegable Gate 1/2 approvals, and tenant-scoping tests
- [ ] `M13-02` — `workspace_invites` migration, Magic Invite Link creation/redemption/revocation services & UI/CLI flows
