# integrations Delta Specification

## ADDED Requirements

### Requirement: Operator environment keys reach only the plugin default endpoint
`plugin_config` SHALL refuse a workspace integration whose plugin `required_secrets` are not stored (non-empty) by the workspace while its stored `base_url` differs from the plugin's default `base_url`. A custom endpoint SHALL bring its own key. `ollama` SHALL never read `OPENAI_API_KEY`.

#### Scenario: Custom endpoint without a stored key is refused
- **WHEN** a workspace saves `openrouter`, `brave`, `tinyfish`, `dataforseo` or `openai_compat` with a custom `base_url` and no stored key
- **THEN** `plugin_config` raises an error naming the missing secret
- **AND** no adapter is built, so the environment key is never sent
- **Tests:** `tests/test_llm_cost_and_key_scope.py::test_custom_base_url_without_stored_key_is_refused`, `tests/test_llm_cost_and_key_scope.py::test_structured_call_refuses_env_key_on_custom_endpoint`, `tests/test_llm_cost_and_key_scope.py::test_empty_stored_key_counts_as_missing`, `tests/test_llm_cost_and_key_scope.py::test_default_url_variants_do_not_get_the_env_key`

#### Scenario: A refused endpoint fails the run and the connection test
- **WHEN** a run, the brief keyword step or Connected Apps **Test** meets that refusal
- **THEN** the run moves to `failed` with the message (the brief does not fall back to estimated keywords), and the integration gets `last_test_ok = false`
- **Tests:** `tests/test_llm_cost_and_key_scope.py::test_run_with_refused_endpoint_fails_instead_of_staying_running`, `tests/test_llm_cost_and_key_scope.py::test_connection_test_records_refused_endpoint`, `tests/test_llm_cost_and_key_scope.py::test_brief_keywords_fail_on_refused_endpoint`

#### Scenario: Default endpoint may use the environment key
- **WHEN** a workspace saves a plugin at its default `base_url` with no stored key
- **THEN** `plugin_config` returns its `Settings` with the environment key
- **Tests:** `tests/test_llm_cost_and_key_scope.py::test_default_base_url_may_use_env_key`

#### Scenario: Custom endpoint with its own key is accepted
- **WHEN** a workspace saves a custom `base_url` with its own non-empty key
- **THEN** `plugin_config` returns its `Settings` with that key
- **Tests:** `tests/test_llm_cost_and_key_scope.py::test_custom_base_url_with_own_key_is_accepted`

#### Scenario: Ollama ignores OPENAI_API_KEY
- **WHEN** `ollama` has no `api_key` and `OPENAI_API_KEY` is set
- **THEN** the client is built with the key `ollama`
- **Tests:** `tests/test_llm_cost_and_key_scope.py::test_ollama_never_reads_openai_api_key`

## MODIFIED Requirements

### Requirement: Universal OpenAI-compatible and local Ollama LLM plugins
The system SHALL provide `openai_compat` and `ollama` plugins implementing `LLMPort` registered under `macy.llm`, supporting structured `instructor` outputs, per-stage model selection, SSRF validation on custom base URLs, a per-call `unit_cost_usd` setting, and `$0.000000` cost tracking only when the endpoint host resolves only to loopback, RFC 1918 or IPv6 ULA addresses (not link-local, metadata or unspecified) (`ADR-016`, `ADR-031`, `F22 AC7`).

#### Scenario: Local Ollama LLM completes structured prompt with zero USD spend
- **WHEN** `ollama` executes `complete(prompt, schema=...)` against a configured local Ollama endpoint
- **THEN** it returns a validated structured response matching `schema` and records `$0.000000` cost in `usage_ledger`
- **Tests:** `tests/test_zero_key_llm_adapters.py::test_ollama_zero_key_healthcheck_and_structured_call`, `tests/test_llm_cost_and_key_scope.py::test_local_endpoint_records_zero_cost`
