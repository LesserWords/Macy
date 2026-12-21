# Tasks — proposals on older revisions and the proposal 409 hint (#221)

## Vertical Slices (`Red → Green → Refactor`)

- [x] **1. Red**
  - `tests/test_m18_06_ai_proposals.py` fails for both rules.

- [x] **2. Green**
  - `engine/services.py`, `engine/api/errors.py`.
  - **Verify:** `uv run pytest tests/test_m18_06_ai_proposals.py`; `sh scripts/check.sh`.
