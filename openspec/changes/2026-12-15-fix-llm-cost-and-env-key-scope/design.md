# Design — LLM cost and env-key scope fix

## Context

- `engine/llm.py` `structured_call` sends non-OpenRouter adapters through `_execute_non_openrouter` and records `cost_usd = 0` with vendor `custom`.
- `engine/integrations/config.py` `plugin_config` builds `Settings` from stored settings and secrets. Missing secrets fall back to `Settings` defaults, which read environment keys.
- `engine/services.py` `_missing_required_secrets` already says env fallbacks do not count, but only list and **Test** use it. `engine/pipeline.py` and `engine/llm.py` do not.

## Decisions

1. **One host rule.** `resolves_to_local_only(hostname)` in `engine/safe_http.py` resolves with `getaddrinfo`. Every address must be loopback, RFC 1918 or IPv6 ULA (`fc00::/7`); IPv4-mapped IPv6 is unwrapped first. `ipaddress.is_private` is not used: it also accepts link-local and metadata (`169.254.169.254`, `fd00:ec2::254` is excluded explicitly), unspecified and other reserved ranges. A resolution failure counts as not local. CGNAT (`100.64.0.0/10`) is not local, so Tailscale hosts need a price. `M18-06` `require_local_llm_url` should wrap this helper, not add a second rule.
2. **Price per HTTP request, not per token.** `UniversalOpenAILLM.complete` returns a `dict` without usage. A flat `unit_cost_usd` needs no port change and matches `brave` and `tinyfish`. The adapter calls instructor with `max_retries=0`, so `structured_call` owns every retry, counts each request it sends, and charges each one, also when the call fails (#162 removed the adapter's `calls_made` counter). `verify_claims` escalations go through `structured_call` (#152), so each one has its own priced row. `unit_cost_usd` has 6 decimal places, so it cannot round to 0 in `numeric(12,6)`.
3. **Refuse before the call.** `call_cost_usd()` runs before the first request, so an unknown price spends nothing.
4. **Key scope in `plugin_config`.** Both run paths (`pipeline._resolve_port_adapter`, `llm._resolve_llm_adapter`) and **Test** call it, so one check covers all of them. It raises `IntegrationMisconfigured` (a `ValueError`): `execute_run` marks the run `failed` with the message, and **Test** sets `last_test_ok = false`. A secret counts as stored only when non-empty, because `dataforseo` falls back to the env when the stored password is empty.
5. **Default endpoint.** `Settings.model_fields["base_url"].get_default(call_default_factory=True)`, compared after trimming `/`.

```mermaid
flowchart TD
    A["plugin_config(port)"] --> B{"required secrets stored?"}
    B -->|"yes"| OK["Settings"]
    B -->|"no"| C{"base_url == plugin default?"}
    C -->|"yes"| OK
    C -->|"no"| R1["ValueError: needs its own key"]
    OK --> D["structured_call"]
    D --> E{"unit_cost_usd > 0?"}
    E -->|"yes"| P["call, ledger = cost x calls"]
    E -->|"no"| F{"resolves_to_local_only(host)?"}
    F -->|"yes"| Z["call, ledger US$ 0"]
    F -->|"no"| R2["ValueError: Unknown cost"]
```

## Risks

- **Existing public `openai_compat` rows stop running** until the owner sets `unit_cost_usd`. Mitigation: the error names the field; this is the intended fail-closed change.
- **Saved `base_url` equal to an old default.** If the operator changes `OPENAI_BASE_URL`, rows without a key are refused. Mitigation: store a key or re-save.
- **No retry on claim escalation.** `verify_claims` asks the LLM once per claim (`structured_call` with `max_retries=0`), so one malformed answer fails the verification. Mitigation: the owner re-runs it; a charged retry loop there is a follow-up.
- **Missing OpenRouter cost.** The row keeps tokens and the generation id at a ceiling estimate (US$ 150 per million tokens, at least US$ 0.01) with an `error` note, so the caps count it, and the run stops. Reconcile with OpenRouter's `/generation` endpoint if it ever happens.
- **DNS lookups.** `resolves_to_local_only` runs `getaddrinfo` before each priced-or-local call. A 2 s timeout and a 30 s cache came with #151 (`2026-12-15-fix-llm-transport-pinning`).
- **DNS rebinding and redirects (out of scope).** The `openai` client resolves the host again at connect time and follows redirects. A host that answers private at check time and public later, or a local server that redirects to a paid API, could run at US$ 0. Only a party that controls the saved host or its DNS can do this, and the key it gets is the one the workspace stored (Decision 4), never an env key. Fixed by #151 (`2026-12-15-fix-llm-transport-pinning`): the transport is pinned to the checked addresses, redirects are off, and a private host needs `free_local` to run at US$ 0.
