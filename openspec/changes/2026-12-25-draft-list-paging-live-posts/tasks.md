# Tasks — #323, #324

## Vertical Slices (`Red → Green → Refactor`)

- [x] **S1. Live posts count (#323)**
  - **Red:** `tests/test_studio_draft_list_api.py`, `web/src/__tests__/DraftPaging.test.tsx`, `tests/e2e/test_marketing_studio_e2e.py`.
  - **Green:** `engine/db.py`, `engine/api/routes_admin.py`, `web/src/App.tsx`, `web/src/locales/`.
  - **Verify:** `uv run pytest tests/test_studio_draft_list_api.py`, `npm --prefix web test`.
- [x] **S2. Draft list paging (#324)**
  - **Red:** the test files above and `web/src/__tests__/DraftSafety.test.tsx`.
  - **Green:** `engine/db.py`, `engine/services.py`, `engine/api/routes_editorial.py`, `web/src/`.
  - **Verify:** the commands above and `npm --prefix web run typecheck`.
