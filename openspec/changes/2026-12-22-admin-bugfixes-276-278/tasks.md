# Tasks — admin bug fixes

## Vertical Slices (`Red → Green → Refactor`)

- [x] **S1. Home spend, source topics and audit events (#276, #277, #278)**
  - **Red:** `tests/test_issues_276_278.py`, `web/src/__tests__/HomeSpend.test.tsx`.
  - **Green:** `web/src/App.tsx`; `engine/services.py`; `engine/db.py`.
  - **Verify:** `uv run pytest tests/test_issues_276_278.py`; `npm --prefix web test -- HomeSpend`.
