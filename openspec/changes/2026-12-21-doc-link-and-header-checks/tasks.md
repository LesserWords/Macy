# Tasks — Markdown link and MODIFIED header checks

## Vertical Slices (`Red → Green → Refactor`)

- [x] **S1. MODIFIED headers exist in the main spec (#242)**
  - **Red:** `tests/test_h2_05_traceability.py`.
  - **Green:** `scripts/check_traceability.py`; drop the stale `MODIFIED` block of `2026-11-10-m5-01b-runtime-ui-parity` (m16-03 removed that requirement); milestone delivery runbook §5 item 15.
  - **Verify:** `uv run python scripts/check_traceability.py`.

- [x] **S2. Relative Markdown links resolve (#243)**
  - **Red:** `tests/test_h2_05_traceability.py`.
  - **Green:** `scripts/check_traceability.py`; fix the `user-guide.md` link in `docs/templates/guide.md`.
  - **Verify:** `uv run python scripts/check_traceability.py`.
