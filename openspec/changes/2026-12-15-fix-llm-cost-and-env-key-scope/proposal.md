# Proposal

**Plan Item:** none — security fix found by `macy-code-reviewer` while reviewing #146 (`M18-06`) and #147 (`M18-05`)
**Features:** `F05`, `F17`, `F22`
**ADRs:** `ADR-005`, `ADR-008`, `ADR-016`, `ADR-031`

## Why

Two shipped gaps let spend or keys escape the owner's controls:

1. **US$ 0 on paid endpoints.** The workspace `llm` port accepts `openai_compat` and `ollama` with any `base_url`, also public hosts such as `https://api.openai.com/v1`. `engine/llm.py` records every non-OpenRouter call as vendor `custom` at US$ 0. These calls therefore skip the monthly and run caps of `ADR-016`.
2. **Operator env keys go to any `base_url`.** `openrouter`, `brave`, `tinyfish`, `dataforseo` and `openai_compat` fall back to an environment key (`OPENROUTER_API_KEY`, `BRAVE_API_KEY`, `TINYFISH_API_KEY`, `DATAFORSEO_PASSWORD`, `OPENAI_API_KEY`) when the workspace stores none. `plugin_config` does not check this, so a workspace admin who saves a custom `base_url` receives the operator's key at that host. This is high risk in Team mode.

## What Changes

- **Host classification:** new helper `engine.safe_http.resolves_to_local_only(hostname)`. It resolves the host and returns `True` only when every address is loopback, RFC 1918 or IPv6 ULA (not link-local, metadata or unspecified). `host.docker.internal` passes because it resolves to a private address. The name alone never decides.
- **Priced or refused LLM calls:**
  - `openai_compat` and `ollama` get `Settings.unit_cost_usd` (US$ per call, default `0`).
  - `UniversalOpenAILLM.call_cost_usd()` returns the price. It refuses with an **Unknown cost** error when the price is `0` and the host is not local.
  - `structured_call` gets the price before the first call, then records `unit_cost_usd × calls made` in `usage_ledger`. A refusal makes no network call.
  - `healthcheck()` (Connected Apps **Test**) runs the same check.
- **Env keys stay on default endpoints:**
  - `plugin_config` refuses when a plugin's `required_secrets` are not stored by the workspace and the stored `base_url` differs from the plugin's default. The error names the missing secret. The default comes from the plugin `Settings`, so an operator-set `OPENAI_BASE_URL` stays allowed.
  - `openai_compat` declares `required_secrets = ("api_key",)`.
  - `ollama` never reads `OPENAI_API_KEY`.

## Out of Scope

- Per-token pricing from provider `usage` fields. A flat per-call price is a conservative upper bound the owner sets.
- An operator allowlist of extra endpoints for env keys. The plugin default (and `OPENAI_BASE_URL`) covers the current setups.
- The `llm_local` port and `require_local_llm_url` of `M18-06`. That slice can build on `resolves_to_local_only`.
- Integration inheritance (`M18-05`). Its parent-secret rule (same endpoints) stays as it is; this check runs on the resolved row.
- Third-party `llm` plugins that do not subclass `UniversalOpenAILLM`.

## Capabilities

### New Capabilities
- None.

### Modified Capabilities
- `spend`: non-local LLM calls are priced or refused.
- `integrations`: env keys only reach the plugin's default endpoint; `ollama`/`openai_compat` US$ 0 only on local hosts.
