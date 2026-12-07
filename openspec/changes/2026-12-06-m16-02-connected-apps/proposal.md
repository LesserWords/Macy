# Proposal

**Plan Item:** `M16-02` — Connected Apps in Studio
**Issue:** #28
**Features:** `F05`, `F19`
**ADRs:** `ADR-008`, `ADR-031`, `ADR-036`

## Why

The `M16` parity table lists Integrations as a Streamlit screen with no Studio home. `M16-03` removes Streamlit.

## What Changes

- **API:** `GET /api/v1/integrations` (read tier) returns the configured apps with `secret_set` booleans (never secret values or masks), the plugins per port with their field specs, and the stack presets. `PUT /api/v1/admin/integrations/{port}`, `POST /api/v1/admin/integrations/preset`, and `POST /api/v1/admin/integrations/{port}/test` call the admin-tier services.
- **Test Connection** returns `{ok, message}`; a failed check is a result, not an error.
- **Connected Apps** in Workspace Settings: quick setup presets (`pocket_free`, `local_ollama`, `pro_cloud`), a list with plain status badges (Connected, Could not connect, Not tested), and one form per app built from the plugin field specs. A saved secret shows as *Saved*; an empty secret field keeps it. `pt-BR` and `en-US`.

## Out of Scope

- Per-stage model editing (`models_by_stage`): Studio keeps the saved value.
- Webhooks, the join page, and the Onboarding Wizard (next `M16-02` PRs).

## Capabilities

### New Capabilities
- None.

### Modified Capabilities
- `admin-ui`: Studio Connected Apps.
