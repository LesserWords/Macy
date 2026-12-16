# Tasks — LLM transport pinning (#151)

## Vertical Slices (`Red → Green → Refactor`)

- [x] **1. OpenSpec Proposal & Validation**
  - Propose `2026-12-15-fix-llm-transport-pinning` (`spend` delta); amend `ADR-016` and `ADR-031`; remove the residual-risk notes in `ADR-047` and the `#150` design.
  - **Verify:** `npx --yes @fission-ai/openspec@1.16.0 validate --all --strict --no-interactive`.

- [x] **2. Slice 1 — Lookup, pinning, free choice**
  - **Red:** `tests/test_llm_transport_pinning.py` fails on: rebinding inside and after the cache; a redirect to a public host; a slow resolver; a repeated lookup; a private host at price `0`; a priced host on a metadata address.
  - **Green:** `lookup_host`, `_checked_addresses`, pinned `httpcore2` network backend, `Settings.free_local`.
  - **Verify:** `uv run pytest tests/test_llm_transport_pinning.py tests/test_llm_cost_and_key_scope.py tests/test_zero_key_llm_adapters.py`.

- [ ] **3. Quality gate and review**
  - **Verify:** `sh scripts/check.sh`; `macy-code-reviewer` verdict in the PR body.
