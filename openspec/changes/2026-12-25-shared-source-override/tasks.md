# Tasks — shared source override

## Vertical Slices (`Red → Green → Refactor`)

- [ ] **S1. Per-workspace switch and refused edits**
  - **Red:** `tests/test_shared_source_override.py`.
  - **Green:** `db/migrations/20261224000001_workspace_source_overrides.sql`; `db/schema.sql`; `engine/db.py`; `engine/services.py`.
  - **Verify:** `uv run pytest tests/test_shared_source_override.py`; `npx --yes squawk-cli db/migrations/*.sql`.

- [ ] **S2. Sources screen**
  - **Red:** `web/src/__tests__/SourcesSettings.test.tsx`; `tests/e2e/test_marketing_studio_e2e.py`.
  - **Green:** `web/src/pages/settings/SourcesSettings.tsx`; `web/src/locales/en-US.json`; `web/src/locales/pt-BR.json`.
  - **Verify:** `npm --prefix web test -- SourcesSettings`; `uv run pytest tests/e2e/test_marketing_studio_e2e.py -k check_all`.
