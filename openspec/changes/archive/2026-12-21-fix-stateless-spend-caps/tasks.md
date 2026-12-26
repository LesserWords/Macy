# Tasks — no priced LLM request without caps and a ledger row (#194)

## Vertical Slices (`Red → Green → Refactor`)

- [x] **1. OpenSpec Proposal & Validation**
  - Propose `2026-12-21-fix-stateless-spend-caps` (`spend` delta); amend `ADR-016`.
  - **Verify:** `npx --yes @fission-ai/openspec@1.16.0 validate --all --strict --no-interactive`.

- [x] **2. Red**
  - `tests/test_spend_caps.py` fails for the three helpers, `structured_call` and stateless adapt.

- [x] **3. Green**
  - `engine/llm.py`, `engine/production/writer.py`, `engine/production/rewrite.py`, `engine/quality/evaluate.py`, `engine/services.py`, `evals/test_regression.py`.
  - **Verify:** `uv run pytest tests/test_spend_caps.py tests/test_adapt_brand.py`.

- [x] **4. Quality gate and review**
  - **Verify:** `sh scripts/check.sh`; `macy-code-reviewer` verdict in the PR body.
