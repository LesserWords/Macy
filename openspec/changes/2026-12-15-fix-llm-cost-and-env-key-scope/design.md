# Design — LLM cost and env-key scope fix

## Context

- `engine/llm.py` `structured_call` sends non-OpenRouter adapters through `_execute_non_openrouter` and records `cost_usd = 0` with vendor `custom`.
- `engine/integrations/config.py` `plugin_config` builds `Settings` from stored settings and secrets. Missing secrets fall back to `Settings` defaults, which read environment keys.
- `engine/services.py` `_missing_required_secrets` already says env fallbacks do not count, but only list and **Test** use it. `engine/pipeline.py` and `engine/llm.py` do not.

## Decisions

1. **One host rule.** `resolves_to_local_only(hostname)` in `engine/safe_http.py` resolves with `getaddrinfo`. Every address must be loopback or private (`ipaddress.is_private`). A resolution failure counts as not local. CGNAT (`100.64.0.0/10`) is not private, so Tailscale hosts need a price.
2. **Price per call, not per token.** `UniversalOpenAILLM.complete` returns a `dict` without usage. A flat `unit_cost_usd` needs no port change and matches `brave` and `tinyfish`. Each retry counts as a call.
3. **Refuse before the call.** `call_cost_usd()` runs before the first request, so an unknown price spends nothing.
4. **Key scope in `plugin_config`.** Both run paths (`pipeline._resolve_port_adapter`, `llm._resolve_llm_adapter`) and **Test** call it, so one check covers all of them. A secret counts as stored only when non-empty, because `dataforseo` falls back to the env when the stored password is empty.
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
- **DNS rebinding** between the check and the request could reach a public host at US$ 0. Only a party that controls the DNS of the saved host can do this, and that party must also store its own key (Decision 4).
