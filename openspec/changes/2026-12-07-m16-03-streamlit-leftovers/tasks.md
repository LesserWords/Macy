# Tasks — `M16-03` Streamlit leftovers (slice 2b)

## Vertical Slices (`Red → Green → Refactor`)

- [x] **1. OpenSpec Proposal & Validation**
  - Propose `2026-12-07-m16-03-streamlit-leftovers` (`admin-ui`, `operations` deltas) and run `openspec validate --all --strict --no-interactive`.

- [ ] **2. Studio saves the UI language; remove gettext leftovers**
  - **Red:** `tests/test_m16_03_streamlit_leftovers.py`.
  - **Green:** locale route and Studio wiring; delete `engine/i18n.py`, `locales/`, `check_translations.py`, `babel`; live E2E probes Studio.

- [ ] **3. Docs & Universal Quality Gate**
  - Update `docs/plans/M16.md`; pass `sh scripts/check.sh`.
