# Tasks — `H2-07`

## Vertical Slices (`Red → Green → Refactor`)

- [x] **1. OpenSpec Proposal & Validation**
  - Propose `2026-12-05-h2-07-branch-protection` (`operations` delta) and run `openspec validate --all --strict --no-interactive`.

- [x] **2. Slice 1 — Runbook payload matches CI**
  - **Test:** `test_required_checks_match_ci_jobs`, `test_protection_needs_review_and_blocks_force_push_and_deletion`, `test_runbook_gives_commands_for_dev_and_main`.
  - **Docs:** "Branch Protection (`H2-07`)" section in `docs/runbook.md`.

- [x] **3. Docs & Universal Quality Gate**
  - Tick `H2-07` in `docs/plans/H2.md` and `ROADMAP.md`; pass `sh scripts/check.sh`.
