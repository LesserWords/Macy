# spend Delta Specification

## ADDED Requirements

### Requirement: No priced LLM request without caps and a ledger row
The system SHALL send a priced LLM request only with a connection and a workspace, through the cap checks and one `usage_ledger` row (`ADR-016`). `structured_call`, `write_draft_with_prompt`, `rewrite_draft` and `evaluate` SHALL refuse a priced adapter without them with `UnmeteredLLMCall` before any request. Stateless adapt SHALL run only on the free fake LLM.

#### Scenario: Helper called without a connection
- **WHEN** `structured_call`, the writer, rewrite or evaluate helper gets a priced adapter and no connection or workspace
- **THEN** `UnmeteredLLMCall` is raised and no request is sent; a `FakeLLM` call still runs
- **Tests:** `tests/test_spend_caps.py::test_with_prompt_helper_refuses_a_priced_call_without_a_ledger`, `tests/test_spend_caps.py::test_structured_call_refuses_a_priced_adapter_without_a_ledger`

#### Scenario: Helper called with a workspace
- **WHEN** the writer, rewrite or evaluate helper gets a priced adapter, a connection, a workspace and a run, within the caps
- **THEN** one request is sent and exactly one ledger row is written with the stage, prompt version, vendor and cost
- **Tests:** `tests/test_spend_caps.py::test_with_prompt_helper_writes_one_ledger_row`, `tests/test_spend_caps.py::test_with_prompt_helper_is_refused_at_the_monthly_cap`, `tests/test_spend_caps.py::test_with_prompt_helper_refuses_a_run_outside_the_workspace`

#### Scenario: Stateless adapt with a priced LLM
- **WHEN** stateless adapt runs with `offline=False`, from the service, the CLI or the stateless MCP tool
- **THEN** `UnmeteredLLMCall` is raised (the CLI exits 1, MCP returns `INVALID_STATE`) and no request is sent
- **Tests:** `tests/test_spend_caps.py::test_stateless_adapt_refuses_a_priced_llm`, `tests/test_spend_caps.py::test_cli_stateless_adapt_refuses_a_priced_llm`, `tests/test_spend_caps.py::test_stateless_mcp_adapt_refuses_a_priced_llm`
