# Tasks — Gate cost

## Vertical Slices (`Red → Green → Refactor`)

- [x] **S1. Stale web build, short way back and parallel pytest (#335)**
  - **Red:** `tests/test_check_sh.py`, `tests/test_h2_01_test_db_isolation.py`, `web/src/__tests__/WorkspaceMemory.test.tsx`.
  - **Green:** `scripts/check.sh`, `scripts/check_web_build.sh`, `tests/dbenv.py`, `tests/conftest.py`, `tests/e2e/conftest.py`, `infra/compose.test-db.yaml`, `.github/workflows/ci.yml`, `web/src/App.tsx`; runbook and developer guide.
  - **Verify:** `uv run pytest tests/test_check_sh.py tests/test_h2_01_test_db_isolation.py`; one parallel and one single-process run of the suite on the same commit.
