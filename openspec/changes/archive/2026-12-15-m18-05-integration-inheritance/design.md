# Design — `M18-05` Integration inheritance

## Context

`workspace_integrations` holds one row per `(workspace_id, port)` with `plugin`, `settings`, and Fernet `secrets` (`ADR-008`). Every runtime read goes through `engine.integrations.config.plugin_config`. Test connection (`_execute_test_integration`) fails with "Needs key" when the row has no stored secret (#128).

## Decisions

1. **Data model — per-port link table** (see `ADR-046` for options).

   ```sql
   CREATE TABLE workspace_integration_links (
     workspace_id uuid NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
     port text NOT NULL CHECK (port IN ('llm','news_search','extractor','keyword_provider','feed_source')),
     parent_workspace_id uuid NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
     created_by uuid NOT NULL REFERENCES users(id),
     created_at timestamptz NOT NULL DEFAULT now(),
     last_test_ok boolean,
     last_tested_at timestamptz,
     PRIMARY KEY (workspace_id, port),
     CHECK (workspace_id <> parent_workspace_id)
   );
   ```

   A plain `CREATE TABLE` passes `squawk`. No existing row changes.

2. **Resolution order** (one SQL read joining own row, link, parent row, and parent membership of `created_by`):

   ```mermaid
   flowchart TD
     A["plugin_config(ws, port)"] --> B{"Own row?"}
     B -- "yes" --> C{"Own secrets?"}
     C -- "yes" --> O["Own row"]
     C -- "no" --> D{"Active link + parent secrets, same plugin, settings equal except the plugin's CHILD_SETTINGS?"}
     D -- "yes" --> M["Own settings + parent secrets"]
     D -- "no" --> O
     B -- "no" --> E{"Active link + parent row?"}
     E -- "yes" --> P["Parent plugin, settings, secrets"]
     E -- "no" --> X["IntegrationMissing → caller env fallback"]
   ```

   "Active link" = link row exists and `created_by` is `owner`/`admin` of the parent now.

3. **RBAC:** `set_integration_parent` and `clear_integration_parent` are `_ADMIN` in `ACTION_ROLES`. `set` also calls `_execute_require_role(... parent ..., ("admin",))`. No capability gate (`core`).
4. **Set rules:** without `--port`, link every inheritable port that the parent has an own row for. With `--port`, the parent must have an own row for it. `--replace-own` deletes the child's own rows for the linked ports in the same transaction. Without it, the result names ports that keep an own row (`kept_own`).
   - Studio API: `POST /api/v1/admin/integrations/inherit` and `POST /api/v1/admin/integrations/inherit/clear`. A `PUT` would collide with `PUT /admin/integrations/{port}`.
   - The link table has no parent index: links are a few rows per workspace, and `squawk` requires `CONCURRENTLY`, which cannot run inside the migration transaction.
5. **Events:** `settings.changed` with `entity_type="integration_link"` on the child and on the parent; payloads hold ports and workspace ids, never secrets. Clearing emits only when a link was removed.
   - Parent admins see links in their audit log but cannot clear a child's link themselves. They remove the creator's `owner`/`admin` role in the parent, which turns the link off at once, or ask a child admin to clear it.
6. **Settings guard (deny by default):** the child's own settings get the parent's secrets only when every setting equals the parent's except that plugin's entry in `CHILD_SETTINGS`, keyed by `(port, plugin)`. Only `openrouter` (`default_model`, `models_by_stage`) has one in production: it declares `reports_real_cost`, so its `usage_ledger` rows carry each model's provider cost. The test `fake` is allowlisted for tests only (it spends nothing). `openai_compat` and `ollama` charge one flat `unit_cost_usd` per request whatever the model, so a model change there would run on the parent's account past the child's caps; every field must match. This also blocks another host (`ADR-008`) and changes to cost, data policy, or counts (`ADR-016`). A new plugin or field is denied until classified; `test_only_priced_model_settings_may_differ_from_the_parent` asserts the exact set of inheritable plugins and every field.
   - Without the parent key, a child row with no stored key fails Test connection with "Needs key". On a custom `base_url` it is refused earlier: an operator env key reaches only the plugin's default endpoint (`2026-12-15-fix-llm-cost-and-env-key-scope`, `ADR-031`).
   - `created_by` has no `ON DELETE`: Macy anonymises users and never deletes them.
   - No index on `parent_workspace_id` yet: squawk needs `CREATE INDEX CONCURRENTLY`; add one when link counts grow.
7. **UI:** **Replace this workspace's own keys** asks for confirmation and names the apps whose keys it deletes. Override = save an own key with the existing form; there is no separate Override button.
8. **List shape:** each effective app adds `inherited_from: {workspace_id, slug, name} | null`. Masked secrets come from the effective source. The Studio API keeps `secret_set` booleans only.
9. **Test connection:** runs the effective adapter. For an inherited app, `last_test_ok`/`last_tested_at` go to the link row; the parent row is not touched.
10. **Spend:** callers pass the child `workspace_id` to adapters and `usage_ledger`; no change needed. A test asserts it.

## Risks

| Risk | Mitigation |
|---|---|
| Parent admin loses access but the child keeps using the key | Read-time membership join on `created_by` |
| Child points the parent key at its own host | Settings guard (decision 6), test `test_parent_key_never_goes_to_another_endpoint` |
| Child sets `unit_cost_usd: 0` or `data_policy: allow` on the parent's key | Settings guard, `test_child_cannot_change_cost_or_policy_with_the_parent_key` |
| Child picks a premium model on an unpriced plugin (`openai_compat`, `ollama`) with the parent's key | Per-plugin `CHILD_SETTINGS`, `test_child_cannot_pick_an_unpriced_model_with_the_parent_key` |
| Child publishes to the parent's CMS | `publisher` and `analytics_source` are not inheritable (DB `CHECK`) |
| Hidden cost on the parent's provider account | Caps stay per child; docs say the provider bill is shared |
| Cycles | One hop only; no recursion |
