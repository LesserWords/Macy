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
- **THEN** `usage_ledger` records `0.04` for the two calls made, under the model that was sent (`models_by_stage`, else `default_model`)
- **Tests:** `tests/test_llm_cost_and_key_scope.py::test_priced_public_endpoint_records_cost_per_call`, `tests/test_llm_cost_and_key_scope.py::test_priced_rows_name_the_model_that_was_sent`

#### Scenario: Every request is recorded, also when the call fails
- **WHEN** the provider answers invalid JSON, so Macy retries, or every attempt fails
- **THEN** `usage_ledger` records `unit_cost_usd` for each HTTP request sent; the client library makes no hidden retries
- **Tests:** `tests/test_llm_cost_and_key_scope.py::test_every_http_request_is_recorded_including_failures`

#### Scenario: A provider error is sent once
- **WHEN** the provider answers an HTTP error such as 500 or 401
- **THEN** Macy sends no further request for that call (no SDK retry, no re-ask) and `usage_ledger` records `unit_cost_usd` once
- **Tests:** `tests/test_llm_cost_and_key_scope.py::test_provider_error_is_sent_once_and_charged`

#### Scenario: A priced request checks the caps first
- **WHEN** a priced `openai_compat` request in a run, counted with the earlier attempts of the same call, would pass the run or monthly cap
- **THEN** the cap error is raised before the request is sent, a research item re-raises it instead of recording a failed item, and a run cap reached mid-research leaves the run `blocked(cap_reached)` with no `run.failed` event
- **Tests:** `tests/test_llm_cost_and_key_scope.py::test_priced_call_checks_the_run_cap_before_the_request`, `tests/test_llm_cost_and_key_scope.py::test_retry_checks_the_cap_with_earlier_attempts`, `tests/test_llm_cost_and_key_scope.py::test_run_stopping_errors_are_not_swallowed`, `tests/test_llm_cost_and_key_scope.py::test_cap_reached_mid_research_leaves_the_run_blocked`

#### Scenario: Claim verification escalations are priced or refused
- **WHEN** `verify_claims` escalates a claim to the workspace LLM
- **THEN** the call goes through `structured_call` (stage `verify_claims`): an unpriced public `openai_compat` endpoint is refused before any request, a priced one adds a `custom` row per request, and OpenRouter adds a row with its `usage.cost`
- **Tests:** `tests/test_llm_cost_and_key_scope.py::test_verify_claims_llm_escalation_is_priced_or_refused`, `tests/test_llm_cost_and_key_scope.py::test_verify_claims_escalation_on_openrouter_records_provider_cost`

#### Scenario: Price keeps ledger precision
- **WHEN** `unit_cost_usd` has more than 6 decimal places
- **THEN** the settings are refused, so a price cannot round to US$ 0 in `numeric(12,6)`
- **Tests:** `tests/test_llm_cost_and_key_scope.py::test_unit_cost_keeps_ledger_precision`

#### Scenario: Local endpoint stays at US$ 0
- **WHEN** the host resolves only to loopback addresses, or only to loopback, RFC 1918 or IPv6 ULA addresses (including `host.docker.internal`) with `free_local` set (#151)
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

### Requirement: OpenRouter rows always carry the provider cost
The system SHALL request OpenRouter usage accounting (`usage.include`) on every call, and SHALL charge every OpenRouter request it sends: failed parse attempts, the JSON fallback, and no hidden SDK retry. When a response has no `usage.cost`, the system SHALL keep the ledger row (tokens and generation id) at a ceiling estimate (US$ 150 per million tokens, at least US$ 0.01) so the caps count it, and SHALL fail the call and the run, so spending does not go on unseen.

#### Scenario: Usage accounting is requested
- **WHEN** an OpenRouter call is built
- **THEN** `extra_body.usage` is `{"include": true}`
- **Tests:** `tests/test_llm_cost_and_key_scope.py::test_openrouter_requests_usage_accounting`

#### Scenario: Missing cost keeps the row and fails the run
- **WHEN** an OpenRouter response has no `usage.cost`
- **THEN** `usage_ledger` keeps a row with the tokens, generation id and a ceiling estimate (never US$ 0), `structured_call` raises an error naming `usage.cost`, and no research item, research re-run, hydration or brief evidence step swallows it, so the error reaches the run
- **Tests:** `tests/test_llm_cost_and_key_scope.py::test_openrouter_missing_cost_keeps_the_row_and_fails`, `tests/test_llm_cost_and_key_scope.py::test_research_item_with_missing_cost_fails_the_run`, `tests/test_llm_cost_and_key_scope.py::test_run_stopping_errors_are_not_swallowed`, `tests/test_llm_cost_and_key_scope.py::test_brief_evidence_sweep_does_not_swallow_missing_cost`, `tests/test_llm_cost_and_key_scope.py::test_run_with_missing_provider_cost_fails`

#### Scenario: Every OpenRouter request is charged
- **WHEN** an OpenRouter answer fails validation on every attempt, or the provider answers 401, 402, 403, 429 or 5xx
- **THEN** the failed attempts and the JSON fallback are charged (also when a provider error follows a bad answer), and a provider error is not sent again
- **Tests:** `tests/test_llm_cost_and_key_scope.py::test_openrouter_failed_parse_attempts_are_charged`, `tests/test_llm_cost_and_key_scope.py::test_openrouter_provider_error_is_sent_once`

#### Scenario: Other 4xx keep the JSON fallback
- **WHEN** OpenRouter answers 400 or 404 to the strict-schema request (no endpoint supports it)
- **THEN** the JSON fallback request runs (`ADR-007`)
- **Tests:** `tests/test_llm_cost_and_key_scope.py::test_openrouter_404_still_uses_the_json_fallback`

### Requirement: Child settings only on plugins that report a real cost
Only plugins that declare `reports_real_cost` SHALL appear in `CHILD_SETTINGS` (`ADR-046`), keyed by `(port, plugin)`; the test plugin `fake` is allowlisted for tests only.

#### Scenario: Child model choice only on priced plugins
- **WHEN** `CHILD_SETTINGS` lists a plugin
- **THEN** its key is `(port, plugin)` and the plugin declares `reports_real_cost`, or it is the test plugin `fake`
- **Tests:** `tests/test_llm_cost_and_key_scope.py::test_child_settings_are_keyed_by_port_and_need_real_cost`
