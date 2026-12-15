# Tasks — LLM cost and env-key scope fix

## Vertical Slices (`Red → Green → Refactor`)

- [x] **1. OpenSpec Proposal & Validation**
  - Propose `2026-12-15-fix-llm-cost-and-env-key-scope` (`spend` and `integrations` deltas); amend `ADR-016` and `ADR-031`.
  - **Verify:** `npx --yes @fission-ai/openspec@1.16.0 validate --all --strict --no-interactive`.

- [x] **2. Slice 1 — Host rule and priced LLM calls**
  - **Red:** `tests/test_llm_cost_and_key_scope.py` fails on: local, private and `host.docker.internal` hosts; a local name that resolves public; public host at price `0` refused with no call; priced call recorded × calls.
  - **Green:** `resolves_to_local_only`, `Settings.unit_cost_usd`, `call_cost_usd()`, `structured_call` pricing.
  - **Verify:** `uv run pytest tests/test_llm_cost_and_key_scope.py tests/test_llm.py tests/test_zero_key_llm_adapters.py`.

- [x] **3. Slice 2 — Env keys stay on default endpoints**
  - **Red:** the same file fails on: `openrouter`, `brave`, `tinyfish`, `dataforseo` and `openai_compat` rows with a custom `base_url` and no stored key; `ollama` reading `OPENAI_API_KEY`.
  - **Green:** check in `plugin_config`; `openai_compat.required_secrets`; `ollama` env key off.
  - **Verify:** `uv run pytest tests/test_llm_cost_and_key_scope.py tests/test_integrations.py tests/test_pipeline.py`.

- [x] **4. Quality gate and review**
  - **Verify:** `sh scripts/check.sh`; `macy-code-reviewer` verdict in the PR body.
