# Tasks — `M16-02` Connected Apps

## Vertical Slices (`Red → Green → Refactor`)

- [x] **1. OpenSpec Proposal & Validation**
  - Propose `2026-12-06-m16-02-connected-apps` (`admin-ui` delta) and run `openspec validate --all --strict --no-interactive`.

- [x] **2. Slice 1 — Connected Apps API and screen**
  - **Red:** `tests/test_m16_02_connected_apps_api.py`, the admin guard test, and `web/src/__tests__/ConnectedApps.test.tsx`.
  - **Green:** integration routes in `engine/api/routes_admin.py` and `web/src/pages/settings/ConnectedApps.tsx`.

- [x] **3. Docs & Universal Quality Gate**
  - Update `F19`, `user-guide.md`, and `docs/plans/M16.md`.
  - Pass `sh scripts/check.sh`.
