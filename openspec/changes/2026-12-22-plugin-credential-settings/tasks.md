# Tasks — plugin credential settings

## Vertical Slices (`Red → Green → Refactor`)

- [x] **S1. Credentials are secrets**
  - **Red:** `tests/test_plugin_credentials.py`.
  - **Green:** `engine/integrations/gsc.py`; `engine/integrations/credentials.py`; `engine/services.py`; `engine/cli.py`; `docs/runbook.md`.
  - **Verify:** `uv run pytest tests/test_plugin_credentials.py tests/test_gsc_integration.py`.
