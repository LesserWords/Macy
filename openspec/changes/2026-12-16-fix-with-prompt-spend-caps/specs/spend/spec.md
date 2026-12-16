# spend Delta Specification

## ADDED Requirements

### Requirement: The `*_with_prompt` helpers are capped and recorded
The system SHALL send a priced request from `score_record_with_prompt` or `synthesize_brief_with_prompt` only with a connection and a workspace. Such a request SHALL go through the run and monthly cap checks and SHALL write its `usage_ledger` row (`ADR-016`). A priced adapter without a connection or workspace, or a `run_id` that is not in the workspace, SHALL be refused with `UnmeteredLLMCall` before any request. A free adapter SHALL run without a connection.

#### Scenario: Priced call without a connection
- **WHEN** a helper is called with a priced adapter, or with no adapter, and no connection
- **THEN** `UnmeteredLLMCall` is raised and no request is sent; a `FakeLLM` call still runs
- **Tests:** `tests/test_spend_caps.py::test_with_prompt_helper_refuses_a_priced_call_without_a_ledger`

#### Scenario: Run outside the workspace
- **WHEN** a helper is called with a connection and a workspace, and a `run_id` of another workspace
- **THEN** `UnmeteredLLMCall` is raised, no request is sent and no ledger row is written
- **Tests:** `tests/test_spend_caps.py::test_with_prompt_helper_refuses_a_run_outside_the_workspace`

#### Scenario: Workspace at the monthly cap
- **WHEN** a helper is called with a connection, a workspace and a run, and the next request passes the monthly cap
- **THEN** `MonthlyCapReached` is raised, no request is sent, and the ledger gets only the US$ 0 error row that every refused call writes
- **Tests:** `tests/test_spend_caps.py::test_with_prompt_helper_is_refused_at_the_monthly_cap`

#### Scenario: Call within the caps
- **WHEN** a helper is called with a connection, a workspace and a run, within the caps
- **THEN** one request is sent and exactly one ledger row is written with the stage, the run and the unit price
- **Tests:** `tests/test_spend_caps.py::test_with_prompt_helper_writes_one_ledger_row`
