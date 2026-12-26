# Tasks — Red evidence for web tests

## Vertical Slices (`Red → Green → Refactor`)

- [x] **S1. Red evidence runs changed web tests (#244)**
  - **Red:** `tests/test_h2_06_templates.py`.
  - **Green:** `scripts/red_evidence.py`; CI job `red-evidence` sets up Node; developer guide; `ADR-043`.
  - **Verify:** `uv run pytest tests/test_h2_06_templates.py`.
