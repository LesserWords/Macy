# Tasks — `M16-01` Sources Settings

## Vertical Slices (`Red → Green → Refactor`)

- [x] **1. OpenSpec Proposal & Validation**
  - Propose `2026-12-06-m16-01-sources-settings` (`admin-ui` delta) and run `openspec validate --all --strict --no-interactive`.

- [x] **2. Slice 1 — Sources API and screen**
  - **Red:** `tests/test_m16_01_sources_api.py` adds, edits, switches off, and refuses a duplicate source; the admin guard test covers the new routes; `web/src/__tests__/SourcesSettings.test.tsx` drives the screen.
  - **Green:** Source routes in `engine/api/routes_admin.py` and `web/src/pages/settings/SourcesSettings.tsx`.

- [x] **3. Docs & Universal Quality Gate**
  - Update `F19`, `user-guide.md`, and `docs/plans/M16.md`.
  - Pass `sh scripts/check.sh`.
