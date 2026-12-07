# Tasks — `M16-01` Admin Settings

## Vertical Slices (`Red → Green → Refactor`)

- [x] **1. OpenSpec Proposal & Validation**
  - Propose `2026-12-06-m16-01-admin-settings` (`admin-ui` delta) and run `openspec validate --all --strict --no-interactive`.

- [x] **2. Slice 1 — Admin-only guard**
  - **Red:** `tests/test_m16_01_admin_api.py` calls every `/api/v1/admin/*` route as `editor` and `viewer` and expects `403`.
  - **Green:** Add `engine/api/routes_admin.py` on admin-tier services only.

- [x] **3. Slice 2 — Switchboard and Team**
  - **Red:** Switching capabilities changes `/api/v1/home` at once; admin invites, revokes, changes a role, and removes a member; `web/src/__tests__/AdminSettings.test.tsx` drives the screen.
  - **Green:** Add `web/src/pages/Settings.tsx` and wire it in `App.tsx`.

- [x] **4. Docs & Universal Quality Gate**
  - Update `F19`, `user-guide.md`, and tick the items in `docs/plans/M16.md`.
  - Pass `sh scripts/check.sh`.
