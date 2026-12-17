# integrations Delta Specification

## ADDED Requirements

### Requirement: Optional local LLM port
The registry SHALL expose an optional port `llm_local` for `ollama` and `openai_compat`. After `validate_llm_base_url`, `require_local_llm_url` SHALL resolve the base URL host and need every address loopback or RFC 1918 / ULA, none link-local, unspecified, multicast or metadata, at save and in `_resolve_llm_adapter(port="llm_local")`. It is set by `owner` or `admin`, not inheritable, and serves only `target=local`, with no fallback (`M18-06`, `ADR-047`).

#### Scenario: Local target uses the local port
- **WHEN** a workspace has `llm` set to `openrouter` and `llm_local` set to `ollama` at `http://192.168.1.20:11434` with `free_local` (#151), and an editor runs an AI action with `target=local`
- **THEN** the call uses the `ollama` adapter, and the `usage_ledger` row has vendor `custom` and cost `0`
- **Tests:** `tests/test_m18_06_llm_local.py::test_local_target_uses_llm_local`

#### Scenario: Plugin outside the allow-list
- **WHEN** an admin sets `llm_local` to `openrouter`
- **THEN** the save is refused with a validation error
- **Tests:** `tests/test_m18_06_llm_local.py::test_llm_local_plugin_allow_list`

#### Scenario: Paid public endpoint refused as local, for every plugin
- **WHEN** an admin sets `llm_local` to `openai_compat` with base URL `https://api.openai.com/v1`, or to `ollama` with base URL `https://openrouter.ai/api/v1`
- **THEN** each save is refused with a validation error that names the host
- **Tests:** `tests/test_m18_06_llm_local.py::test_llm_local_refuses_public_host`

#### Scenario: Metadata and link-local addresses refused
- **WHEN** an admin sets `llm_local` to a hostname that resolves to `169.254.169.254`, or to `http://[fd00:ec2::254]`, or to `http://0.0.0.0:11434`
- **THEN** each save is refused with a validation error, although Python's `is_private` is true for those addresses
- **Tests:** `tests/test_m18_06_llm_local.py::test_llm_local_refuses_metadata_and_link_local`

#### Scenario: Public default caught at call time
- **WHEN** `llm_local` is `ollama` with no saved base URL and `OLLAMA_BASE_URL` points to a public host
- **THEN** a `target=local` action fails with a validation error before any LLM call, and no `usage_ledger` row is written
- **Tests:** `tests/test_m18_06_llm_local.py::test_llm_local_rechecked_at_resolve`

#### Scenario: No local port, no fallback
- **WHEN** a workspace has `llm` set to `openrouter` and no `llm_local`, and an editor runs an AI action with `target=local`
- **THEN** the action fails with a validation error; no LLM call is made through `llm` or `OpenRouterLLM()`, and no `usage_ledger` row is written
- **Tests:** `tests/test_m18_06_llm_local.py::test_local_target_without_llm_local_fails`

#### Scenario: Editor cannot set the local port
- **WHEN** an `editor` sets `llm_local` through the API or the CLI (`integrations set --port llm_local`)
- **THEN** the call fails with `PERMISSION_DENIED` and the integration is unchanged
- **Tests:** `tests/test_m18_06_llm_local.py::test_editor_cannot_set_llm_local`

#### Scenario: Priced app refused as local
- **WHEN** an admin sets `llm_local` to `ollama` or `openai_compat` with `unit_cost_usd` above 0, or a saved priced row reaches the adapter build
- **THEN** the save, or the build, fails with a validation error that says the app must be free, the save writes no `llm_local` row, and the build makes no LLM call
- **Tests:** `tests/test_m18_06_llm_local.py::test_llm_local_refuses_a_priced_app`, `tests/test_m18_06_llm_local.py::test_priced_local_row_is_refused_when_the_adapter_is_built`

#### Scenario: LAN or private host needs free_local
- **WHEN** an admin sets `llm_local` to a LAN host such as `http://192.168.1.20:11434` without `free_local`
- **THEN** the save is refused with a validation error that names the **Free on a private (LAN) address** setting
- **Tests:** `tests/test_m18_06_llm_local.py::test_llm_local_lan_host_needs_free_local`

#### Scenario: Address re-checked at connect time
- **WHEN** a host name passed `require_local_llm_url` at build time, and the next connect resolves it to a public address (DNS rebinding)
- **THEN** the adapter refuses the connection before any request is sent
- **Tests:** `tests/test_m18_06_llm_local.py::test_a_name_that_moves_to_a_public_address_is_refused_at_connect`, `tests/test_llm_transport_pinning.py::test_rebinding_after_the_cache_expires_is_refused`
