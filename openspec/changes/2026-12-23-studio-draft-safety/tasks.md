# Tasks — #305, #306, #308, #310

## Vertical Slices (`Red → Green → Refactor`)

- [x] **S1. Unsaved changes (#305)**
  - **Red:** `web/src/__tests__/DraftSafety.test.tsx`.
  - **Green:** `web/src/App.tsx`, `web/src/pages/DraftStudio.tsx`, `web/src/locales/`.
  - **Verify:** `npm --prefix web test`, `npm --prefix web run typecheck`.
- [x] **S2. Draft list (#306)**
  - **Red:** `tests/test_studio_draft_list_api.py`.
  - **Green:** `engine/db.py`, `engine/services.py` (list only), `engine/api/routes_editorial.py`, `web/src/lib/status.ts`.
  - **Verify:** `uv run pytest tests/test_studio_draft_list_api.py`.
- [x] **S3. Sent as draft (#308)**
  - **Red:** both test files above.
  - **Green:** list query, `web/src/pages/DraftStudio.tsx`, `web/src/App.tsx`, `web/src/locales/`.
  - **Verify:** both test files above.
- [x] **S4. Broken paste (#310)**
  - **Red:** `web/src/__tests__/SendToAI.test.tsx`.
  - **Green:** `web/src/components/SendToAI.tsx`, `web/src/locales/`.
  - **Verify:** `npm --prefix web test`.
- [x] **S5. Journey and evidence**
  - **Green:** one step with axe in `tests/e2e/test_marketing_studio_e2e.py`; screenshots at 375 and 1280 px.
- [x] **S6. Review findings (#305, #306, #308, #310, #312)**
  - **Red:** the two test files above and `tests/test_studio_draft_list_api.py`.
  - **Green:** `web/src/App.tsx`, `web/src/pages/DraftStudio.tsx`, `web/src/components/`, `engine/db.py`, `engine/services.py` (publication record), `engine/api/routes_editorial.py`.
  - **Verify:** `scripts/check.sh`.
