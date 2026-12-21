# Tasks — `H2-02`

## Vertical Slices (`Red → Green → Refactor`)

- [x] **1. OpenSpec Proposal & Validation**
  - Propose `2026-12-05-h2-02-stack-smoke` (`operations` delta) and run `openspec validate --all --strict --no-interactive`.

- [x] **2. Slice 1 — Probe logic**
  - **Red/Green:** `tests/test_h2_02_stack_smoke.py` proves the probes pass on an `ADR-041`-shaped server and name every misrouted service on today's routing.

- [x] **3. Slice 2 — Real stacks are red**
  - Boot both stacks locally on isolated ports and record the failing probes (see `design.md`).

- [x] **4. Slice 3 — CI job**
  - Add `stack-smoke` with `continue-on-error: true`.

- [x] **5. Docs & Universal Quality Gate**
  - Update `docs/runbook.md` and tick `H2-02` in `docs/plans/H2.md`; pass `sh scripts/check.sh`.
