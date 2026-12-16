# spend Delta Specification

## ADDED Requirements

### Requirement: Provider-cost requests check the caps first
The system SHALL check the run and monthly caps before each provider-cost structured call and before its JSON fallback, so that no call starts once spend has reached a cap (`ADR-016`). A call refused at the run cap SHALL leave a run that is not `running` in its status.

#### Scenario: Claim escalations near the monthly cap
- **WHEN** `verify_claims` escalates three claims through a provider-cost adapter and the second reply passes the monthly cap
- **THEN** `MonthlyCapReached` is raised and the third request is not sent
- **Tests:** `tests/test_spend_caps.py::test_provider_cost_requests_stop_at_the_monthly_cap`

#### Scenario: JSON fallback after billed failed attempts
- **WHEN** the billed failed attempts of a structured call reach the monthly cap
- **THEN** `MonthlyCapReached` is raised and the JSON fallback request is not sent
- **Tests:** `tests/test_spend_caps.py::test_json_fallback_is_not_sent_past_the_monthly_cap`

#### Scenario: Capped call on a finished run
- **WHEN** a later stage calls the LLM with the `run_id` of a completed run that is at its run cap
- **THEN** `BudgetCapReached` is raised, a `budget.cap_reached` event is sent, and the run stays `completed`
- **Tests:** `tests/test_spend_caps.py::test_capped_call_on_a_finished_run_keeps_its_status`

#### Scenario: Missing cost estimate scales with tokens
- **WHEN** a provider-cost reply for 1,000 tokens has no `usage.cost`
- **THEN** the row is recorded at US$ 0.15 and the call raises `UnknownLLMCost`
- **Tests:** `tests/test_spend_caps.py::test_missing_cost_estimate_scales_with_tokens`

### Requirement: Unit-priced requests are counted by Macy
The system SHALL count the requests it sends to a unit-priced adapter and charge `unit_cost_usd` for each, whether or not the adapter keeps a counter.

#### Scenario: Priced plugin without a counter
- **WHEN** a plugin declares `call_cost_usd() = 0.02` and keeps no `calls_made`
- **THEN** one call records US$ 0.02
- **Tests:** `tests/test_spend_caps.py::test_priced_plugin_without_a_call_counter_is_charged`

### Requirement: Only the fake LLM runs without a price
The system SHALL run an adapter without a price only when it is a `FakeLLM`. Any other adapter without `call_cost_usd()` or `reports_real_cost` SHALL be refused as **Unknown cost** before any request. The `llm` plugin lookup SHALL be cached per process.

#### Scenario: Wrapper without a price
- **WHEN** an adapter that is not a `FakeLLM` declares no price
- **THEN** `structured_call` raises `UnknownLLMCost` and sends nothing, while a `FakeLLM` subclass runs
- **Tests:** `tests/test_spend_caps.py::test_only_the_fake_llm_runs_without_a_price`

#### Scenario: Plugin lookup is cached
- **WHEN** two provider-cost calls run in one process
- **THEN** the entry points are scanned at most once
- **Tests:** `tests/test_spend_caps.py::test_llm_plugin_discovery_is_cached`
