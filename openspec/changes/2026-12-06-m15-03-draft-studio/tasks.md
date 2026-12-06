# Tasks — `M15-03`

## Vertical Slices (`Red → Green → Refactor`)

- [x] **1. OpenSpec Proposal & Validation**
  - Propose `2026-12-06-m15-03-draft-studio` (`admin-ui`, `approvals` deltas) and run `openspec validate --all --strict --no-interactive`.

- [x] **2. Slice 1 — `edit_draft` service**
  - **Test:** `test_edit_returns_draft_to_quality_check`, `test_edit_refuses_final_older_or_empty`.
  - **Code:** `services.edit_draft`, `db.update_draft_payload`, `ACTION_ROLES` entry.

- [x] **3. Slice 2 — Draft routes**
  - **Test:** `test_draft_studio_routes_roundtrip`, `test_viewer_cannot_change_draft`, `test_budget_cap_is_plain_language`.
  - **Code:** `engine/api/routes_editorial.py`.

- [x] **4. Slice 3 — Draft Studio screen**
  - **Test:** `web/src/__tests__/DraftStudio.test.tsx`.
  - **Code:** `web/src/pages/DraftStudio.tsx`, `DraftQueue.tsx`, `ApiError` in `lib/api.ts`, locale keys.

- [x] **5. Docs & Quality Gate**
  - Tick `M15-03` in `M15.md` and `ROADMAP.md`; update `F15`, `F19`, user guide.
  - Pass `sh scripts/check.sh`, `npm --prefix web test`, `npm --prefix web run typecheck`.
