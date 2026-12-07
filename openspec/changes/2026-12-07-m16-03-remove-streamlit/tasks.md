# Tasks — `M16-03` Remove Streamlit (slice 2)

## Vertical Slices (`Red → Green → Refactor`)

- [x] **1. OpenSpec Proposal & Validation**
  - Propose `2026-12-07-m16-03-remove-streamlit` (`operations` delta) and run `openspec validate --all --strict --no-interactive`.

- [x] **2. Slice 1 — Delete Streamlit and its sign-in**
  - **Red:** `tests/test_m16_03_remove_streamlit.py`.
  - **Green:** deletions, dependency removal, env and deploy cleanup, test removal, Studio journeys.

- [x] **3. Docs & Universal Quality Gate**
  - Update `docs/plans/M16.md`; pass `sh scripts/check.sh`.
