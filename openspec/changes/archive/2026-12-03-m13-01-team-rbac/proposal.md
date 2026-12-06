# Proposal

**Plan Item:** `M13-01` — Workspace RBAC (`admin` / `editor` / `viewer`), Delegable Approvals & Opt-In `team-collab` Capability
**Issue:** #25
**Features:** `F01`, `F10`, `F15`, `F17`, `F22`
**ADRs:** `ADR-009`, `ADR-013`, `ADR-029`, `ADR-030`, `ADR-037`

## Why

Macy currently restricts `memberships.role` strictly to `'owner'` and locks Gate 1 (`decide_topic`, `bulk_reject_topics`), Gate 2 (`decide_draft`), and `publish_draft` exclusively to `campaign.created_by` (`ADR-013`). That prevents a marketing team from approving ideas or publishing drafts when an administrator configures the workspace, while offering no `editor` or `viewer` role separation to protect encrypted integration keys, webhooks, or spend caps. At the same time, solo users running `compose.pocket.yaml` or `macy[core] --stateless` must experience zero new clutter or breaking behavior.

## What Changes

- **Non-blocking PostgreSQL role constraint upgrade:** Extend `memberships_role_check` via `NOT VALID` + `VALIDATE CONSTRAINT` (`squawk`-clean) to allow `'owner'`, `'admin'`, `'editor'`, and `'viewer'`, normalizing legacy `'owner'` to `'admin'` in domain logic.
- **Opt-in `team-collab` capability plugin (`ADR-029`, `ADR-037`):** Add `default_enabled: bool = True` to `CapabilityManifest` and register `TeamCollabCapability` (`slug="team-collab"`, `default_enabled=False`) under `macy.capabilities` so Solo Pocket and legacy workspaces leave `team-collab` off by default unless explicitly enabled.
- **Three-role RBAC & member management (`engine/contracts.py`, `engine/db.py`, `engine/services.py`):**
  - `admin` (`owner` alias): full workspace control, including `set_workspace_member_role` (with last-admin protection), integrations, webhooks, campaigns/spend caps, brand rules, sources, and capabilities.
  - `editor`: daily editorial and SEO audit execution (`run_now`, `run_week`, `generate_brief`, `write_draft`, `evaluate_draft`, `run_url_audit`, etc.), plus delegable Gate 1/2 approvals and publishing when `team-collab` is enabled; fail-closed (`PermissionError`) on integrations, webhooks, campaign/spend-cap mutations, capability switches, and member role changes.
  - `viewer`: read-only workspace access; fail-closed (`PermissionError`) on all mutating services.

## Out of Scope

- Magic Invite Links (`workspace_invites` table, CLI `macy invite`, and Team UI panel) — scheduled next in `M13-02`.
- `infra/compose.team.yaml` and Caddy `/mcp` + `/.well-known` routing — scheduled in `M13-03`.

## Capabilities

### New Capabilities
- None (`team-collab` is registered as a plugin within the existing `capabilities` spec).

### Modified Capabilities
- `access`: Support `admin` / `editor` / `viewer` roles (`owner` normalized to `admin`), role-based service authorization, last-admin protection on `set_workspace_member_role`, and strict cross-workspace isolation.
- `approvals`: Allow any workspace `admin` or `editor` to execute Gate 1 (`decide_topic`, `bulk_reject_topics`), Gate 2 (`decide_draft`), and `publish_draft` when `team-collab` is enabled, while preserving creator-only locking when `team-collab` is disabled.
- `capabilities`: Add `default_enabled` manifest metadata and opt-in `team-collab` capability plugin (disabled by default in Solo Pocket / unset workspace configs).
