# Tasks — `M16-02` Webhooks

## Vertical Slices (`Red → Green → Refactor`)

- [x] **1. OpenSpec Proposal & Validation**
  - Propose `2026-12-07-m16-02-webhooks` (`admin-ui` delta) and run `openspec validate --all --strict --no-interactive`.

- [x] **2. Slice 1 — Webhooks API and screen**
  - **Red:** `tests/test_m16_02_webhooks_api.py`, the admin guard test, and `web/src/__tests__/Webhooks.test.tsx`.
  - **Green:** webhook routes in `engine/api/routes_admin.py` and `web/src/pages/settings/Webhooks.tsx`.

- [x] **3. Docs & Universal Quality Gate**
  - Update `F19`, `user-guide.md`, and `docs/plans/M16.md`.
  - Pass `sh scripts/check.sh`.
