# Tasks — `H2-05`

## Vertical Slices (`Red → Green → Refactor`)

- [x] **1. OpenSpec Proposal & Validation**
  - Propose `2026-12-05-h2-05-traceability` (`tooling` delta) and run `openspec validate --all --strict --no-interactive`.

- [x] **2. Slice 1 — Scenario → test**
  - **Test:** `test_repo_scenarios_name_existing_tests`, `test_scenario_check_finds_missing_tests`.
  - **Code:** `scenario_violations`; `Tests:` lines in the started `2026-12-05-*` changes.

- [x] **3. Slice 2 — ADR claims → Compose**
  - **Test:** `test_repo_adrs_carry_claims_that_match_compose`, `test_claim_check_compares_compose`, `test_claim_check_needs_the_engine_to_read_the_default`, `test_default_capabilities_follow_the_stack_setting`.
  - **Code:** `claim_violations`; `macy-claims` in `ADR-038`, `ADR-039`; registry reads `MACY_DEFAULT_CAPABILITIES`.

- [x] **4. Wiring, Docs & Quality Gate**
  - **Test:** `test_check_runs_in_check_sh_and_ci`.
  - Call the check from `check.sh` and CI `check`; update `docs/plans/README.md` step 5 and the developer guide; tick `H2-05` in `H2.md` and `ROADMAP.md`.
  - Pass `sh scripts/check.sh`.
