# Tasks — spend caps on the provider-cost path (#162)

## Vertical Slices (`Red → Green → Refactor`)

- [x] **1. OpenSpec Proposal & Validation**
  - Propose `2026-12-16-spend-caps-provider-cost` (`spend` delta); amend `ADR-016`.
  - **Verify:** `npx --yes @fission-ai/openspec@1.16.0 validate --all --strict --no-interactive`.

- [x] **2. Red**
  - `tests/test_spend_caps.py` fails on each gap.

- [ ] **3. Green**
  - `engine/llm.py`; test doubles that ran free become `FakeLLM` subclasses.
  - **Verify:** `uv run pytest tests/test_spend_caps.py tests/test_spend_followups.py tests/test_llm_cost_and_key_scope.py tests/test_llm.py`.

- [ ] **4. Quality gate and review**
  - **Verify:** `sh scripts/check.sh`; `macy-code-reviewer` verdict in the PR body.
