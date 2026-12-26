# Proposal

**Plan Item:** `M18-05` — Integration inheritance from a parent workspace
**Issue:** _to open with the PR_
**Features:** `F01`, `F05`, `F17`, `F19`
**ADRs:** `ADR-008`, `ADR-009`, `ADR-016`, `ADR-037`, `ADR-042`, `ADR-046`

## Why

An owner with one workspace per brand must enter the same OpenRouter or TinyFish key in every workspace. Each copy is one more encrypted secret to rotate. A key change in one workspace does not reach the others.

## What Changes

- **Link table:** new `workspace_integration_links (workspace_id, port, parent_workspace_id, …)`. One row means: "for this port, use the parent's app when this workspace has no key of its own" (`ADR-046`).
- **Inheritable ports:** `llm`, `news_search`, `extractor`, `keyword_provider`, `feed_source`. `publisher` and `analytics_source` stay per workspace: they point at a brand's own CMS and data.
- **Resolution at read time** in `plugin_config` (one place for pipeline, LLM, brief, and Test connection):
  1. Own row with secrets → own row.
  2. Own row without secrets + link + parent row with the same plugin and secrets, and own settings equal to the parent's (OpenRouter may differ in model choice) → own settings + parent secrets. Otherwise the own row, without the parent key.
  3. No own row + link → parent row.
  4. Nothing → `IntegrationMissing` (callers keep their env fallback).
- **Tenant isolation:** the acting user must be `owner`/`admin` of both workspaces to set a link. At read time, a link is used only while its creator is still `owner`/`admin` of the parent. One hop only: the parent's own links are not followed.
- **Secrets:** never copied, never returned. Parent rotation and key changes reach children at once.
- **Services:** `set_integration_parent` and `clear_integration_parent` (`ACTION_ROLES` `admin`). `list_integrations` returns effective apps with `inherited_from`. `test_integration` tests the effective app and stores the result on the link row.
- **Spend:** `usage_ledger` and caps stay keyed to the child workspace.
- **CLI:** `macy integrations inherit --workspace X --from Y [--port P] [--replace-own]` and `macy integrations inherit --workspace X --clear [--port P]`.
- **Studio API + Connected Apps:** **Use apps from** selector, **Replace this workspace's own keys** (with a confirmation that names the apps), an **Inherited from \<workspace\>** label, and **Stop**. Override = save an own key with the existing form.
- **Docs:** `ADR-046`, `F05`, user guide, environment-and-credentials guide.

## Out of Scope

- Multi-level chains (grandparent apps).
- Inheriting `publisher` or `analytics_source`.
- Sharing spend caps or usage across workspaces.
- An env-var fallback for keys in all workspaces.
- New MCP tools. `macy_workspace_status` counts effective apps.

## Capabilities

### New Capabilities
- None.

### Modified Capabilities
- `integrations`: workspaces inherit apps from a parent workspace per port.
