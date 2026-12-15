# integrations Delta Specification

## ADDED Requirements

### Requirement: Optional local LLM port
The registry SHALL expose an optional port `llm_local` that accepts only the `ollama` and `openai_compat` plugins and uses `validate_llm_base_url`. It SHALL be configured per workspace by `owner` or `admin` and SHALL NOT be inheritable from a parent workspace. AI actions with `target=local` SHALL resolve this port; pipeline stages SHALL keep using `llm` (`M18-06`, `ADR-031`, `ADR-047`).

#### Scenario: Local target uses the local port
- **WHEN** a workspace has `llm` set to `openrouter` and `llm_local` set to `ollama`, and an editor runs an AI action with `target=local`
- **THEN** the call uses the `ollama` adapter, and the `usage_ledger` row has vendor `custom` and cost `0`
- **Tests:** `tests/test_m18_06_llm_local.py::test_local_target_uses_llm_local`

#### Scenario: Plugin outside the allow-list
- **WHEN** an admin sets `llm_local` to `openrouter`
- **THEN** the save is refused with a validation error
- **Tests:** `tests/test_m18_06_llm_local.py::test_llm_local_plugin_allow_list`
