# ADR-046: Workspaces Inherit Integrations from a Parent Workspace per Port

**Status:** Accepted (owner approved scope 2026-12-15) · **Date:** 2026-12-15 · **Deciders:** Product owner
**Related:** features `F01`, `F05`, `F17`, `F19`, `ADR-008`, `ADR-009`, `ADR-016`, `ADR-037`, `ADR-042`

> **Reference:** [ADR-008](ADR-008-user-configured-integrations.md) · [ADR-009](ADR-009-multi-workspace-foundations.md) · [F05](../features/F05-integrations-management.md) · [M18-05 change](../../openspec/changes/2026-12-15-m18-05-integration-inheritance/proposal.md)

## Context
`ADR-009` isolates each workspace, and `ADR-008` stores each workspace's keys encrypted in `workspace_integrations`. An owner with one workspace per brand enters the same OpenRouter key in each one. Copies drift, and a rotation must touch every workspace.

## Options considered
| Option | Complexity | Fit |
|---|---|---|
| A. `workspaces.integration_parent_id` (one parent for all ports) | Low | Cannot keep `publisher` per brand; no per-port choice |
| B. `inherit_from_workspace_id` column on `workspace_integrations` | Medium | Rows need `plugin NOT NULL`; a link-only row breaks every reader of the table |
| **C. New `workspace_integration_links (workspace_id, port, parent_workspace_id)` table** (chosen) | Low | Per-port; existing rows and readers unchanged; DB `CHECK` limits ports |
| D. Env-var fallback key for every workspace | Very low | No per-tenant control; bypasses encryption and audit |

## Decision
Select **Option C**.

1. **Inheritable ports:** `llm`, `news_search`, `extractor`, `keyword_provider`, `feed_source`. `publisher` and `analytics_source` stay per workspace.
2. **Resolution at read time** in `plugin_config`: own row with secrets → own settings plus parent secrets for the same plugin, only when every URL and host setting equals the parent's → parent row → `IntegrationMissing`. One hop only. The endpoint rule stops a child admin from sending the parent's key to a host they control.
3. **Isolation:** setting a link needs `owner`/`admin` in the child and the parent, checked in `engine.services`. A link resolves only while its creator is still `owner`/`admin` of the parent (SQL join at read time).
4. **Secrets:** never copied or returned. Masked values and `secret_set` booleans only.
5. **Spend:** `usage_ledger` rows and caps stay with the child workspace (`ADR-016`).

## Consequences
- Easier: one key per provider; parent rotation reaches every child; brand workspaces keep their own CMS.
- Harder: provider bills combine across linked workspaces; owners must read per-child spend to see who spent what.
- Gap: parent admins see each link in their audit log but cannot clear it from the parent. They remove the creator's role in the parent (the link stops at once) or ask a child admin.

## Revisit when
- An owner needs more than one hop (agency → client → brand), or
- A child must inherit `publisher`.

## Action items
- [x] `M18-05` — Link table, resolution, services, CLI, Studio, docs.
