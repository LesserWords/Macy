# spend Delta Specification

## ADDED Requirements

### Requirement: Non-local LLM endpoints are priced or refused
The system SHALL record a non-OpenRouter LLM call at `unit_cost_usd` × HTTP requests sent, also when the call fails (`ADR-016`). When `unit_cost_usd` is `0`, the system SHALL run the call at US$ 0 only if every address of the `base_url` host is loopback, RFC 1918 or IPv6 ULA (not link-local, metadata or unspecified). Otherwise it SHALL refuse with an **Unknown cost** error before any network call.

#### Scenario: Public endpoint without a price is refused
- **WHEN** a workspace `llm` uses `openai_compat` at `https://api.openai.com/v1` with `unit_cost_usd = 0`
- **THEN** `structured_call` raises an **Unknown cost** error
- **AND** the adapter makes no request and `usage_ledger` gets no row
- **Tests:** `tests/test_llm_cost_and_key_scope.py::test_public_endpoint_without_price_is_refused_before_any_call`, `tests/test_llm_cost_and_key_scope.py::test_healthcheck_refuses_public_endpoint_without_price`

#### Scenario: Priced public endpoint is recorded per call
- **WHEN** the same endpoint has `unit_cost_usd = 0.02` and the first answer fails validation
- **THEN** `usage_ledger` records `0.04` for the two calls made
- **Tests:** `tests/test_llm_cost_and_key_scope.py::test_priced_public_endpoint_records_cost_per_call`

#### Scenario: Every request is recorded, also when the call fails
- **WHEN** the provider answers invalid JSON, so Macy retries, or every attempt fails
- **THEN** `usage_ledger` records `unit_cost_usd` for each HTTP request sent; the client library makes no hidden retries
- **Tests:** `tests/test_llm_cost_and_key_scope.py::test_every_http_request_is_recorded_including_failures`

#### Scenario: Claim verification escalations are priced or refused
- **WHEN** `verify_claims` escalates a claim to an `openai_compat` LLM
- **THEN** an unpriced public endpoint is refused before any request, and a priced one adds a `custom` row of `unit_cost_usd` per request
- **Tests:** `tests/test_llm_cost_and_key_scope.py::test_verify_claims_llm_escalation_is_priced_or_refused`

#### Scenario: Price keeps ledger precision
- **WHEN** `unit_cost_usd` has more than 6 decimal places
- **THEN** the settings are refused, so a price cannot round to US$ 0 in `numeric(12,6)`
- **Tests:** `tests/test_llm_cost_and_key_scope.py::test_unit_cost_keeps_ledger_precision`

#### Scenario: Local endpoint stays at US$ 0
- **WHEN** the host resolves only to loopback, RFC 1918 or IPv6 ULA addresses, including `host.docker.internal`
- **THEN** the call runs and `usage_ledger` records US$ 0
- **Tests:** `tests/test_llm_cost_and_key_scope.py::test_local_hosts_are_classified_on_resolved_address`, `tests/test_llm_cost_and_key_scope.py::test_local_endpoint_records_zero_cost`

#### Scenario: Metadata, link-local and unspecified addresses are not local
- **WHEN** a host is or resolves to `169.254.169.254`, `fd00:ec2::254`, `fe80::1`, `0.0.0.0` or a multicast address
- **THEN** it is not local, and a price of `0` is refused
- **Tests:** `tests/test_llm_cost_and_key_scope.py::test_local_hosts_are_classified_on_resolved_address`

#### Scenario: A local-looking name that resolves public is not local
- **WHEN** a host named `host.docker.internal` resolves to a public address
- **THEN** it is not local, and a price of `0` is refused
- **Tests:** `tests/test_llm_cost_and_key_scope.py::test_local_hosts_are_classified_on_resolved_address`
