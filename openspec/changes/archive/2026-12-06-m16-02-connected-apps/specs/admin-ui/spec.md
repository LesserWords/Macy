# admin-ui Delta Specification

## ADDED Requirements

### Requirement: Studio Connected Apps without secret leakage
Studio SHALL list connected apps with `secret_set` booleans and SHALL NOT return secret values or masks; admins SHALL save an app, apply a stack preset, and test a connection through admin-tier services (`F05`, `ADR-031`).

#### Scenario: Admin saves an API key
- **WHEN** an admin saves an LLM app with an API key and an editor lists the apps
- **THEN** the list shows `secret_set: {api_key: true}` and no response contains the key or a mask
- **Tests:** `tests/test_m16_02_connected_apps_api.py::test_connected_apps_never_return_secrets`, `tests/test_m16_01_admin_api.py::test_admin_routes_refuse_editor_and_viewer`, `web/src/__tests__/ConnectedApps.test.tsx`

#### Scenario: Presets and Test Connection
- **WHEN** an admin applies `pocket_free`, tests the extractor, applies `local_ollama`, and tests the LLM
- **THEN** the apps match the preset, the extractor test returns `ok: true`, the LLM test returns `ok: false` with a plain message, and an unknown preset returns `400`
- **Tests:** `tests/test_m16_02_connected_apps_api.py::test_presets_apply_and_test_connection_reports_status`, `web/src/__tests__/ConnectedApps.test.tsx`
