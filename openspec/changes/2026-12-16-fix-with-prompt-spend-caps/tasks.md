# Tasks — spend caps on the `*_with_prompt` helpers (#171)

## Vertical Slices (`Red → Green → Refactor`)

- [x] **1. OpenSpec Proposal & Validation**
  - Propose `2026-12-16-fix-with-prompt-spend-caps` (`spend` delta); amend `ADR-016`.
  - **Verify:** `npx --yes @fission-ai/openspec@1.16.0 validate --all --strict --no-interactive`.

- [x] **2. Red**
  - `tests/test_spend_caps.py` fails for both helpers.

- [ ] **3. Green**
  - `engine/llm.py`, `engine/strategy/score.py`, `engine/strategy/brief.py`, `evals/test_regression.py`.
  - **Verify:** `uv run pytest tests/test_spend_caps.py tests/test_scoring.py tests/test_brief.py evals/test_regression.py`.

- [ ] **4. Quality gate and review**
  - **Verify:** `sh scripts/check.sh`; `macy-code-reviewer` verdict in the PR body.
