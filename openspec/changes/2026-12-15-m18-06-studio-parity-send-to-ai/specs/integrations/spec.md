# integrations Delta Specification

## ADDED Requirements

### Requirement: Optional local LLM port
The registry SHALL expose an optional port `llm_local` that accepts `ollama`, or `openai_compat` whose base URL host is a loopback or private IP literal, `localhost`, `host.docker.internal` or a single-label name. Other hosts SHALL be refused at save. It SHALL be set per workspace by `owner` or `admin`, SHALL NOT be inheritable, and SHALL serve only AI actions with `target=local` (`M18-06`, `ADR-031`, `ADR-047`).

#### Scenario: Local target uses the local port
- **WHEN** a workspace has `llm` set to `openrouter` and `llm_local` set to `ollama`, and an editor runs an AI action with `target=local`
- **THEN** the call uses the `ollama` adapter, and the `usage_ledger` row has vendor `custom` and cost `0`
- **Tests:** `tests/test_m18_06_llm_local.py::test_local_target_uses_llm_local`

#### Scenario: Plugin outside the allow-list
- **WHEN** an admin sets `llm_local` to `openrouter`
- **THEN** the save is refused with a validation error
- **Tests:** `tests/test_m18_06_llm_local.py::test_llm_local_plugin_allow_list`

#### Scenario: Paid public endpoint refused as local
- **WHEN** an admin sets `llm_local` to `openai_compat` with base URL `https://api.openai.com/v1`
- **THEN** the save is refused with a validation error that names the host, and no AI action can reach that endpoint at US$ 0
- **Tests:** `tests/test_m18_06_llm_local.py::test_llm_local_refuses_public_host`

#### Scenario: Editor cannot set the local port
- **WHEN** an `editor` sets `llm_local` through the API, MCP or CLI
- **THEN** the call fails with `PERMISSION_DENIED` and the integration is unchanged
- **Tests:** `tests/test_m18_06_llm_local.py::test_editor_cannot_set_llm_local`
