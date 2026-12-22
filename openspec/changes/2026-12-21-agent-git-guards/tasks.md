# Tasks — Agent git guards

## Vertical Slices (`Red → Green → Refactor`)

- [x] **S1. Tests cannot reach an exported git repository**
  - **Red:** `tests/test_git_env.py`.
  - **Green:** `tests/conftest.py`, `tests/gitenv.py`, `scripts/red_evidence.py`.
  - **Verify:** `uv run pytest tests/test_git_env.py`.
- [x] **S2. The gate refuses an exported git location**
  - **Red:** `tests/test_check_sh.py`.
  - **Green:** `scripts/check.sh`.
  - **Verify:** `uv run pytest tests/test_check_sh.py`.
- [x] **S3. A merged PR closes the issues it names**
  - **Red:** `tests/test_close_merged_issues.py`.
  - **Green:** `scripts/close_merged_issues.py`; runbook §6.1; PR template.
  - **Verify:** `uv run pytest tests/test_close_merged_issues.py`.
- [x] **S4. Edge cases of the close run (#268)**
  - **Red:** `tests/test_close_merged_issues.py`.
  - **Green:** `scripts/close_merged_issues.py`; runbook §6.1; developer guide.
  - **Verify:** `uv run pytest tests/test_close_merged_issues.py`.
