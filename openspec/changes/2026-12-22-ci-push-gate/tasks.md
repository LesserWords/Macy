# Tasks — CI push gate

## Vertical Slices (`Red → Green → Refactor`)

- [x] **S1. A dev push of a green PR tree skips the heavy jobs (#246)**
  - **Red:** `tests/test_ci_push_gate.py`.
  - **Green:** `scripts/ci_push_gate.py`; `.github/workflows/ci.yml`; runbook.
  - **Verify:** `uv run pytest tests/test_ci_push_gate.py`.
