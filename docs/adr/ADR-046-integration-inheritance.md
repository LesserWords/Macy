# ADR-046: Workspaces Inherit Integrations from a Parent Workspace per Port

**Status:** Accepted (owner approved scope 2026-12-15) · **Date:** 2026-12-15 · **Deciders:** Product owner
**Related:** features `F01`, `F05`, `F17`, `F19`, `ADR-008`, `ADR-009`, `ADR-016`, `ADR-037`, `ADR-042`

> **Reference:** [ADR-008](ADR-008-user-configured-integrations.md) · [ADR-009](ADR-009-multi-workspace-foundations.md) · [F05](../features/F05-integrations-management.md) · [M18-05 change](../../openspec/changes/archive/2026-12-15-m18-05-integration-inheritance/proposal.md)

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
2. **Resolution at read time** in `plugin_config`, in this order:
   1. The own row has secrets → use the own row (own key wins).
   2. The own row has no secrets, an active link exists, and the parent row has the same plugin and secrets → own settings plus parent secrets, **only** when every own setting equals the parent's except the plugin's `CHILD_SETTINGS`: `default_model` and `models_by_stage` for `openrouter`, which declares `reports_real_cost` (its rows carry each model's provider cost); `model_name` and `models_by_stage` for the test `fake`, allowlisted for tests only; none for every other plugin. `CHILD_SETTINGS` is keyed by `(port, plugin)`. Otherwise use the own row without the parent key.
   3. No own row and an active link → the parent row.
   4. Nothing → `IntegrationMissing`.

   One hop only. The deny-by-default rule stops a child admin from sending the parent's key to another host, or from changing `unit_cost_usd`, `data_policy`, or result counts on the parent's account. Only `openrouter` lets the child pick another model, because its `usage_ledger` rows carry each model's real cost against the child's caps. `openai_compat` and `ollama` log calls at cost 0, so there every setting, model included, must match; this can loosen once those calls are priced.
3. **Isolation:** setting a link needs `owner`/`admin` in the child and the parent, checked in `engine.services`. A link resolves only while its creator is still `owner`/`admin` of the parent (SQL join at read time).
4. **Secrets:** never copied or returned. Masked values and `secret_set` booleans only.
5. **Spend:** `usage_ledger` rows and caps stay with the child workspace (`ADR-016`).

## Consequences
- Easier: one key per provider; parent rotation reaches every child; brand workspaces keep their own CMS.
- Harder: provider bills combine across linked workspaces; owners must read per-child spend to see who spent what.
- Provider: on `openrouter` a child may pick a model from another provider family on the parent's account. The parent's `data_policy` still applies, but the upstream provider and its jurisdiction can change.
- Trust: a child that uses the parent row (no own row) also uses the parent's settings at read time. Any parent admin can change them, for example an `openai_compat` `base_url`, and the child's prompts then go there. A child admin accepts this when they link; they keep control with an own row.
- Gap: parent admins see each link and each clear in their audit log but cannot clear a link from the parent. They can remove the creator's `owner`/`admin` role in the parent (the link stops at once). When the creator is the parent's only owner, that is not possible: the parent owner must ask a child admin. A new parent key does not help, because links resolve at read time. A parent-side revoke is a follow-up.

## Revisit when
- An owner needs more than one hop (agency → client → brand), or
- A child must inherit `publisher`.

## Action items
- [x] `M18-05` — Link table, resolution, services, CLI, Studio, docs.
