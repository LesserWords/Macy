# Tasks — key rotation coverage

## Vertical Slices (`Red → Green → Refactor`)

- [x] **S1. Rotate all values under the instance key**
  - **Red:** `tests/test_key_rotation_coverage.py`.
  - **Green:** `engine/integrations/config.py`; `engine/cli.py`; `docs/runbook.md`.
  - **Verify:** `uv run pytest tests/test_key_rotation_coverage.py`.

- [x] **S2. Replace an unreadable app secret**
  - **Red:** `tests/test_key_rotation_coverage.py`.
  - **Green:** `engine/services.py`; `docs/runbook.md`.
  - **Verify:** `uv run pytest tests/test_key_rotation_coverage.py`.

- [x] **S3. Use the stored key in each Pocket command**
  - **Red:** `tests/test_key_rotation_coverage.py`.
  - **Green:** `engine/cli.py`, with the shared `ensure_pocket_secrets(create=False)`; `docs/runbook.md`.
  - **Verify:** `uv run pytest tests/test_key_rotation_coverage.py`.
