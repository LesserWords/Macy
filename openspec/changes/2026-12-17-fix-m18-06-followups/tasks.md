# Tasks — M18-06 follow-ups

## Vertical Slices (`Red → Green → Refactor`)

- [x] **S1. Red evidence fails on assertions only (#212)**
  - **Red:** `tests/test_h2_06_templates.py`.
  - **Green:** `scripts/red_evidence.py`, `ADR-043`, developer guide.
  - **Verify:** `uv run pytest tests/test_h2_06_templates.py`.

- [x] **S2. Traceability per ticked slice (#213)**
  - **Red:** `tests/test_h2_05_traceability.py`.
  - **Green:** `scripts/check_traceability.py`, milestone delivery runbook.
  - **Verify:** `uv run python scripts/check_traceability.py`.
