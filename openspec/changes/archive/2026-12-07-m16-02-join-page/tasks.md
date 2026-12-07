# Tasks — `M16-02` Join Page

## Vertical Slices (`Red → Green → Refactor`)

- [x] **1. OpenSpec Proposal & Validation**
  - Propose `2026-12-07-m16-02-join-page` (`admin-ui` delta) and run `openspec validate --all --strict --no-interactive`.

- [x] **2. Slice 1 — Join API, Google invite flow, and page**
  - **Red:** `tests/test_m16_02_join_api.py` and `web/src/__tests__/Join.test.tsx`.
  - **Green:** invite routes in `engine/api/routes_auth.py`, the invite in the Google flow (`engine/api/google_oidc.py`), and `web/src/pages/Join.tsx`.

- [x] **3. Docs & Universal Quality Gate**
  - Update `F01`, `F19`, `user-guide.md`, and `docs/plans/M16.md`.
  - Pass `sh scripts/check.sh`.
