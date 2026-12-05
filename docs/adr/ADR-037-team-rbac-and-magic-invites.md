# ADR-037: Opt-In `team-collab` Capability — Workspace RBAC, Delegable Approvals & Magic Invites

**Status:** Accepted · **Date:** 2026-12-03 · **Deciders:** Product owner
**Related:** features `F01`, `F10`, `F15`, `F17`, `F19`, `F22`, `ADR-009`, `ADR-013`, `ADR-029`, `ADR-030` · PRD §6

> **Reference:** [ADR-013](ADR-013-auth-and-approver.md) · [ADR-029](ADR-029-capability-plugins-and-switchboard.md) · [ADR-030](ADR-030-pocket-single-container-and-local-auth.md) · [M13 Plan](../plans/M13.md)

## Context
[ADR-013](ADR-013-auth-and-approver.md) locked Gate 1/Gate 2 approvals to `campaign.created_by` and required CLI `macy add-owner` to add users. That blocks an unsupervised marketing team, where an admin sets up the workspace once and marketers approve topics, review drafts, and publish daily without viewing API secrets or raising spend caps.

At the same time, solo users running `compose.pocket.yaml` (`ADR-030`) or `--stateless` CLI (`ADR-029`) must not face multi-user invite screens, role selectors, or extra setup steps.

## Options considered
| Option | Complexity | Solo / Pocket Impact | Fit |
|---|---|---|---|
| **A. Three-role RBAC (`admin` / `editor` / `viewer`) + 7-day Magic Invite Links gated by an opt-in `team-collab` capability plugin** (chosen) | Low–Medium | Zero ceremony (`team-collab` off by default in Solo Pocket; solo `owner` maps to `admin`) | Unlocks self-service teams while keeping Solo Pocket 100% friction-free |
| B. External Identity & Org SaaS (Clerk / Auth0) | Medium | Breaks offline/self-contained Pocket auth | Adds external vendor lock-in and per-MAU fees |
| C. Always-on multi-user org screens for every install | Low | Clutters solo Pocket UI with unused invite/role menus | Violates modular Pocket design (`ADR-029`) |

## Decision
Select **Option A**.

```mermaid
flowchart LR
    Boot{"Workspace Preset"}
    Boot -- "pocket_free / local_ollama\n(Solo Pocket Default)" --> Solo["team-collab = disabled\nSingle owner/admin, 0 Invite UI Clutter"]
    Boot -- "Team Stack / Capability Enabled" --> Team["team-collab = enabled\nAdmin | Editor | Viewer + Magic Invites"]
```

1. **Roles (`memberships.role`):** Support `admin` (backward-compatible alias for `owner`), `editor`, and `viewer`:
   - **`admin`:** Full workspace control (Integrations, Spend Caps, Webhooks, Team & Invites, Brand Rules, Campaigns, Approvals, Publish).
   - **`editor`:** Daily marketing operations (Research, Gate 1 decisions, Brief/Draft edits, Gate 2 decisions, Publish, SEO/GEO audits, personal MCP tokens). Blocked from secrets, webhooks, spend cap increases, and member removal.
   - **`viewer`:** Read-only access to reports, drafts, and audits.
2. **Delegable Approvals:** Allow any workspace `admin` or `editor` to execute `decide_topic`, `decide_draft`, and `publish_draft` while recording `decided_by` in Postgres and `events`.
3. **Modular `team-collab` Capability (`macy.capabilities`):**
   - Register `team-collab` in `pyproject.toml` (`macy.capabilities`).
   - Default `team-collab` to **disabled** in Solo Pocket presets (`POCKET_MODE=true`) so solo users never see Team Invite tabs or role badges unless they enable `team-collab` in Capabilities.
   - Default `team-collab` to **enabled** in `compose.team.yaml`.
4. **Magic Invite Links (`workspace_invites`):** Store SHA-256-hashed, single-use, 7-day tokens redeemable via Google OIDC or local PBKDF2 password.
5. **Central action policy (`H1-02`, 2026-12-05):** One table, `engine.services.ACTION_ROLES`, maps each public workspace service to its allowed roles (`read` = all roles, `write` = `admin` + `editor`, `admin` = `admin`). Write and spend services check this table before any work. A contract test fails when a new public workspace service has no entry, or when a role outside its entry is not denied.

## Consequences
- Easier: Marketing teams self-manage members and approvals in the browser; solo Pocket users keep a clean single-user experience.
- Harder: Adds one backward-compatible SQL migration and capability-visibility tests across UI, CLI, and MCP.

## Revisit when
Enterprise customers require SAML/OIDC group sync (SCIM) or custom per-campaign approval chains.

## Action items
- [x] `M13-01` — Add RBAC roles (`admin`/`editor`/`viewer`), delegable Gate 1/2 approvals, and `team-collab` capability plugin (off by default in Solo Pocket)
- [x] `M13-02` — Add `workspace_invites` migration, Magic Invite Link services, CLI `macy invite`, and capability-gated Team UI
- [x] `H1-01` — Require existing accounts to authenticate before invite redemption; never change their credentials or lower their role ([H1 Plan](../plans/H1.md#h1-01))
- [x] `H1-02` — Route every workspace service through one action → roles policy table, with a deny-by-default contract test ([H1 Plan](../plans/H1.md#h1-02))
