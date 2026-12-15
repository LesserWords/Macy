# integrations Delta Specification

## ADDED Requirements

### Requirement: Optional local LLM port
The registry SHALL expose an optional port `llm_local` that accepts only `ollama` and `openai_compat`. For both, `require_local_llm_url` SHALL resolve the base URL host and accept it only if it is `host.docker.internal` or every address is loopback or private, at save and again in `_resolve_llm_adapter(port="llm_local")`. The port is set per workspace by `owner` or `admin`, is not inheritable, and serves only `target=local` (`M18-06`, `ADR-047`).

#### Scenario: Local target uses the local port
- **WHEN** a workspace has `llm` set to `openrouter` and `llm_local` set to `ollama` at `http://host.docker.internal:11434`, and an editor runs an AI action with `target=local`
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

#### Scenario: Public default caught at call time
- **WHEN** `llm_local` is `ollama` with no saved base URL and `OLLAMA_BASE_URL` points to a public host
- **THEN** a `target=local` action fails with a validation error before any LLM call, and no `usage_ledger` row is written
- **Tests:** `tests/test_m18_06_llm_local.py::test_llm_local_rechecked_at_resolve`

#### Scenario: Editor cannot set the local port
- **WHEN** an `editor` sets `llm_local` through the API, MCP or CLI
- **THEN** the call fails with `PERMISSION_DENIED` and the integration is unchanged
- **Tests:** `tests/test_m18_06_llm_local.py::test_editor_cannot_set_llm_local`
