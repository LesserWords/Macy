# Tasks — `M16-03` Guides (slice 3)

## Vertical Slices (`Red → Green → Refactor`)

- [x] **1. OpenSpec Proposal & Validation**
  - Propose `2026-12-07-m16-03-guides` (`operations` delta) and run `openspec validate --all --strict --no-interactive`.

- [x] **2. Guides describe Studio only**
  - **Red:** `tests/test_m16_03_guides.py`.
  - **Green:** guide rewrite and updates; `ADR-014` superseded.

- [x] **3. Docs & Universal Quality Gate**
  - Update `docs/plans/M16.md`; pass `sh scripts/check.sh`.
