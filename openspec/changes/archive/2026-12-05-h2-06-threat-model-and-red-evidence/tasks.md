# Tasks — `H2-06`

## Vertical Slices (`Red → Green → Refactor`)

- [x] **1. OpenSpec Proposal & Validation**
  - Propose `2026-12-05-h2-06-threat-model-and-red-evidence` (`tooling` delta) and run `openspec validate --all --strict --no-interactive`.

- [x] **2. Slice 1 — Threat-model section**
  - **Red:** `tests/test_h2_06_templates.py::test_pr_templates_have_threat_model_section` (scenario "Template section present").
  - **Green:** Add the section to `.github/pull_request_template.md` and `docs/templates/pr-plan.md`.

- [x] **3. Slice 2 — Milestone exit review**
  - **Red:** `test_every_exit_gate_has_architecture_and_security_review` (scenario "Exit gate without review").
  - **Green:** Add the review to `docs/plans/README.md` and to the `H1`, `M15`, `M16`, `M17` exit gates (`H2` already has it).

- [x] **4. Slice 3 — Red-commit evidence**
  - **Red:** `test_red_commit_with_failing_new_tests_passes`, `test_missing_red_commit_fails`, `test_red_commit_whose_tests_pass_fails`, `test_pr_without_test_changes_needs_no_red_commit`, `test_trailer_exempts_refactor_prs`.
  - **Green:** `scripts/red_evidence.py`, CI job `red-evidence`, `ADR-043`.

- [x] **5. Docs & Universal Quality Gate**
  - Document the red commit and `/security-review` in `docs/guides/developer-guide.md`; tick `H2-06` in `docs/plans/H2.md`.
  - Pass `sh scripts/check.sh` to the end.
