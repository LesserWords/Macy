# Tasks — #327

## Vertical Slices (`Red → Green → Refactor`)

- [x] **S1. The worker entry loads the instance key (#327)**
  - **Red:** `tests/test_pocket_bootstrap.py`.
  - **Green:** `engine/__main__.py`, `engine/bootstrap.py`.
- [x] **S2. Error reports include no local variables**
  - **Red:** `tests/test_observability.py`.
  - **Green:** `engine/observability.py`.

**Verify:** `sh scripts/check.sh`.
