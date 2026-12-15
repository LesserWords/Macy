# spend Delta Specification

## ADDED Requirements

### Requirement: Non-local LLM endpoints are priced or refused
The system SHALL record a non-OpenRouter LLM call at `unit_cost_usd × calls made` (`ADR-016`). When `unit_cost_usd` is `0`, the system SHALL run the call at US$ 0 only if every address of the `base_url` host is loopback or private. Otherwise it SHALL refuse with an **Unknown cost** error before any network call.

#### Scenario: Public endpoint without a price is refused
- **WHEN** a workspace `llm` uses `openai_compat` at `https://api.openai.com/v1` with `unit_cost_usd = 0`
- **THEN** `structured_call` raises an **Unknown cost** error
- **AND** the adapter makes no request and `usage_ledger` gets no row
- **Tests:** `tests/test_llm_cost_and_key_scope.py::test_public_endpoint_without_price_is_refused_before_any_call`, `tests/test_llm_cost_and_key_scope.py::test_healthcheck_refuses_public_endpoint_without_price`

#### Scenario: Priced public endpoint is recorded per call
- **WHEN** the same endpoint has `unit_cost_usd = 0.02` and the first answer fails validation
- **THEN** `usage_ledger` records `0.04` for the two calls made
- **Tests:** `tests/test_llm_cost_and_key_scope.py::test_priced_public_endpoint_records_cost_per_call`

#### Scenario: Local endpoint stays at US$ 0
- **WHEN** the host resolves only to loopback or private addresses, including `host.docker.internal`
- **THEN** the call runs and `usage_ledger` records US$ 0
- **Tests:** `tests/test_llm_cost_and_key_scope.py::test_local_hosts_are_classified_on_resolved_address`, `tests/test_llm_cost_and_key_scope.py::test_local_endpoint_records_zero_cost`

#### Scenario: A local-looking name that resolves public is not local
- **WHEN** a host named `host.docker.internal` resolves to a public address
- **THEN** it is not local, and a price of `0` is refused
- **Tests:** `tests/test_llm_cost_and_key_scope.py::test_local_hosts_are_classified_on_resolved_address`
