# Tasks — Agent git guards

## Vertical Slices (`Red → Green → Refactor`)

- [x] **S1. Tests cannot reach an exported git repository**
  - **Red:** `tests/test_git_env.py`.
  - **Green:** `tests/conftest.py`, `tests/gitenv.py`, `scripts/red_evidence.py`.
  - **Verify:** `uv run pytest tests/test_git_env.py`.
