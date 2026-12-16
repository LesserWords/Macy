# Tasks — spend follow-ups (#152)

## Vertical Slices (`Red → Green → Refactor`)

- [x] **1. OpenSpec Proposal & Validation**
  - Propose `2026-12-15-fix-spend-followups` (`spend` delta); amend `ADR-016`.
  - **Verify:** `npx --yes @fission-ai/openspec@1.16.0 validate --all --strict --no-interactive`.

- [x] **2. Red**
  - `tests/test_spend_followups.py` fails on each of the seven gaps.

- [ ] **3. Green**
  - `engine/llm.py`, `engine/budget.py`, `engine/services.py`, `engine/quality/claims.py`, `engine/strategy/brief.py`, `engine/pipeline.py`.
  - **Verify:** `uv run pytest tests/test_spend_followups.py tests/test_llm_cost_and_key_scope.py tests/test_m12_02_hydration_and_brief_depth.py tests/test_m12_01_theme_pool_discovery.py`.

- [ ] **4. Quality gate and review**
  - **Verify:** `sh scripts/check.sh`; `macy-code-reviewer` verdict in the PR body.
