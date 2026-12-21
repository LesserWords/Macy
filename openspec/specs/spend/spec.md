# spend Specification

## Purpose
Enforces per-run and monthly spend caps and provides exact cost accounting across LLM and API calls.

## Requirements

### Requirement: Budget guard enforcement and usage ledger recording
The system SHALL record exact monetary costs in the usage ledger, check budget limits before each paid call and at stage boundaries, transition runs to `blocked(cap_reached)` when the per-run cap is exceeded, refuse new runs when monthly spend cap is reached, and permit resuming runs once caps are raised.

#### Scenario: Call exceeding run cap blocks pipeline execution
- **WHEN** an estimated call cost would cause the run spend to exceed run_cap_usd
- **THEN** the call is blocked, run status changes to blocked(cap_reached), and budget.cap_reached event is emitted

#### Scenario: Accurate monetary accounting in usage ledger
- **WHEN** any paid API or LLM call completes
- **THEN** cost is recorded in usage_ledger with numeric exactness and token counts

#### Scenario: Monthly spend cap reached refuses new runs
- **WHEN** total spend in the current month for a workspace meets or exceeds monthly_cap_usd
- **THEN** triggering a new scheduled or manual run is refused with a clear cap-reached message

#### Scenario: Raising cap on blocked run enables resume
- **WHEN** a run blocked on cap_reached has its run_cap_usd raised
- **THEN** resuming the run unblocks it and execution continues from its current stage

### Requirement: LLM request and response payload persistence
The system SHALL persist debug request and response JSON payloads for LLM calls linked to usage ledger entries.

#### Scenario: LLM payload stored alongside ledger entry
- **WHEN** a structured LLM call completes
- **THEN** its request and response bodies are stored in llm_payloads referenced by usage_id

### Requirement: Cost summary and per-article spend visibility
The system SHALL provide `services.cost_summary` and an Admin UI cost view displaying current-month spend against `monthly_cap_usd`, per-run costs against `run_cap_usd`, and cost per published article compared against the `$5.00` pilot target (`F17 AC5, AC6`, `ADR-016`, `ADR-023`).

#### Scenario: Cost summary computes exact spend against caps, per-run cost, and per-published-article cost from usage ledger
- **WHEN** `services.cost_summary` is called for a workspace with literal `usage_ledger` entries across runs and published articles
- **THEN** it returns exact `Decimal` totals for `monthly_spend_usd`, `monthly_cap_usd`, per-run ledger costs, and per-published-article costs, and flags whether each published article is under the `$5.00` pilot target

#### Scenario: Admin UI renders cost view in pt-BR and en-US
- **WHEN** an authenticated workspace owner opens the Dashboard or Runs & Orchestration screen
- **THEN** spend-to-date against the caps, cost per run, and cost per published article (with the `< $5.00` pilot target) are displayed in the active UI locale

### Requirement: MCP generative tool spend preflight and ledger metering
The system SHALL invoke `services.preflight_mcp_spend` before any LLM or paid keyword/search operation triggered via MCP, meter exact USD spend to `usage_ledger`, and return structured MCP error `BUDGET_CAP_EXCEEDED` on cap breach without calling upstream vendors (`F17`, `F21 AC7`, `ADR-016`, `ADR-027`).

#### Scenario: Budget cap breach halts MCP tool before paid vendor calls
- **WHEN** a generative MCP tool (`macy_score_topics`, `macy_get_editorial_brief`, `macy_generate_draft`, `macy_verify_claims`, or `macy_evaluate_draft`) is invoked after reaching the workspace monthly or per-run spend cap
- **THEN** `services.preflight_mcp_spend` aborts prior to upstream LLM/API execution and returns `BUDGET_CAP_EXCEEDED`

#### Scenario: Completed generative MCP call records exact usage cost
- **WHEN** a generative MCP tool completes an LLM or keyword search operation within budget
- **THEN** `usage_ledger` records the exact `Decimal` USD spend and token counts scoped to `workspace_id` and `run_id`

### Requirement: AI action estimate and projected cap check
`engine.services` SHALL estimate an AI action from prompt length and the 90-day `usage_ledger` rate of the integrated vendor's rows with `cost_usd > 0`, with no LLM or network call. Before an integrated call, `check_monthly_budget(..., estimated_cost=1.5 × estimate)` SHALL refuse with `BUDGET_CAP_EXCEEDED` when month spend plus that reaches the monthly cap. The run cap does not apply to draft actions. `unknown` and **Cost not tracked** need `confirm_unknown_cost` (`M18-06`, `ADR-016`).

#### Scenario: Projected check blocks an action near the cap
- **WHEN** a workspace has US$ 0.04 left this month and an integrated action is estimated at US$ 0.03 (1.5 × 0.03 = US$ 0.045)
- **THEN** the action is refused with `BUDGET_CAP_EXCEEDED` before any LLM call, and no `usage_ledger` row is written
- **Tests:** `tests/test_m18_06_ai_actions_integrated.py::test_projected_check_blocks_near_cap`

#### Scenario: Free rows do not lower the estimate
- **WHEN** the ledger has OpenRouter `write` rows at US$ 0.01 per 1,000 tokens and many `custom` and `fake` rows at US$ 0
- **THEN** the estimate uses only the OpenRouter rows
- **Tests:** `tests/test_m18_06_ai_actions.py::test_estimate_ignores_free_rows`

#### Scenario: No history
- **WHEN** a workspace has no paid `usage_ledger` rows for the stage, or its `llm` is not OpenRouter
- **THEN** the preview says `unknown` or **Cost not tracked**, and the integrated action runs only with `confirm_unknown_cost: true`
- **Tests:** `tests/test_m18_06_ai_actions.py::test_unknown_estimate_needs_confirm`, `tests/test_m18_06_ai_actions_integrated.py::test_unknown_estimate_needs_confirm_to_run`

### Requirement: Brief and write actions obey the run cap of the idea
Brief and write actions SHALL be metered on the idea's run, so they SHALL be refused when that run's spend plus 1.5 × the estimate passes its `run_cap_usd`, before any search or LLM call and without changing the run's status. Writing a draft SHALL be refused when the idea has used all its draft versions (`M18-06` S9, `ADR-016`).

#### Scenario: Brief action stops at the run cap of the idea
- **WHEN** the run of an idea has spent US$ S, its cap is above S + 1 × E and below S + 1.5 × E (E is the estimate), and a member regenerates the brief
- **THEN** the action is refused with `BUDGET_CAP_EXCEEDED` before any search or LLM call, and no brief version is added
- **Tests:** `tests/test_m18_06_brief.py::test_m18_06_brief_run_obeys_the_run_cap_of_the_idea`

#### Scenario: Write draft stops at the run cap of the idea
- **WHEN** the same run cap holds and a member writes a draft from the brief
- **THEN** the write is refused with `BUDGET_CAP_EXCEEDED` before any LLM call, and no draft is added
- **Tests:** `tests/test_m18_06_brief.py::test_m18_06_brief_write_obeys_the_run_cap_of_the_idea`

#### Scenario: Write draft stops at the draft revision limit
- **WHEN** the idea has used all its draft versions and a member previews or writes a draft from the brief
- **THEN** the preview and the write are refused with a plain reason, and no draft is added
- **Tests:** `tests/test_m18_06_brief.py::test_m18_06_brief_write_stops_at_the_revision_limit`

### Requirement: Campaign estimate states its basis
`GET /campaign/estimate` SHALL return a rough estimate at fixed rates with `basis: "fixed_rates"` and `cost_tracked`, true only when the `llm` app runs would use reports the real cost of each call. Studio SHALL label the estimate, say **Cost not tracked** when it is false, and warn when a tracked estimate is above the monthly cap (`M18-06` S11, `ADR-016`).

#### Scenario: Estimate with an app that does not report costs
- **WHEN** the workspace `llm`, own or inherited from a parent workspace, is `fake`, `openai_compat` or `ollama`
- **THEN** the estimate route returns `cost_tracked: false` and the Campaign form says **Cost not tracked**
- **Tests:** `tests/test_m18_06_campaign.py::test_estimate_cost_tracked_only_when_llm_reports_real_cost`, `web/src/__tests__/CampaignBrandSettings.test.tsx`

#### Scenario: Estimate above the monthly cap
- **WHEN** an admin sets 3 articles per week, 20 themes and depth `deep` with an OpenRouter `llm` and a US$ 25 monthly cap
- **THEN** the form shows **Estimated monthly cost: $61.31 (rough guide at fixed rates)** (image briefs on: the per-article part ×1.125) and warns that runs stop when the cap is reached
- **Tests:** `web/src/__tests__/CampaignBrandSettings.test.tsx`, `tests/test_m18_06_campaign.py::test_estimate_route_matches_service`, `tests/e2e/test_marketing_studio_e2e.py`

#### Scenario: Estimate with no AI app set
- **WHEN** the workspace has no `llm` app of its own or from a parent workspace
- **THEN** the estimate route returns `cost_tracked: true`, because runs fall back to OpenRouter, which reports the real cost of each call
- **Tests:** `tests/test_m18_06_campaign.py::test_estimate_cost_tracked_only_when_llm_reports_real_cost`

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

### Requirement: LLM calls connect only to checked addresses
The system SHALL send `openai_compat` and `ollama` requests only to an address of the `base_url` host that the cost rule accepted, with the original `Host` header and TLS server name. It SHALL NOT follow redirects, SHALL refuse a request to any other host, and SHALL NOT use proxy environment variables (`ADR-016`, `ADR-031`).

#### Scenario: DNS changes inside the cache time
- **WHEN** the host resolves to `127.0.0.1` for the check and to a public address afterwards
- **THEN** the request still goes to `127.0.0.1` with `Host` set to the `base_url` host, and the host is resolved once
- **Tests:** `tests/test_llm_transport_pinning.py::test_call_connects_to_the_checked_address_after_dns_changes`

#### Scenario: DNS rebinding after the cache expires
- **WHEN** the cached answer has expired and the host now resolves to a public address at price `0`
- **THEN** the request is refused with **Unknown cost** and no connection is made
- **Tests:** `tests/test_llm_transport_pinning.py::test_rebinding_after_the_cache_expires_is_refused`

#### Scenario: Redirect to another host
- **WHEN** the endpoint answers `302` to a different host, priced or not
- **THEN** the call fails, and the other host is never resolved or contacted
- **Tests:** `tests/test_llm_transport_pinning.py::test_redirect_to_a_public_host_is_not_followed`, `tests/test_llm_transport_pinning.py::test_connection_to_another_host_is_refused_even_when_redirects_are_followed`

#### Scenario: Name with several loopback addresses
- **WHEN** `localhost` resolves to `::1` first and the server listens only on `127.0.0.1`
- **THEN** the request goes to `127.0.0.1`
- **Tests:** `tests/test_llm_transport_pinning.py::test_localhost_falls_back_to_the_next_checked_address`

#### Scenario: Priced host on a metadata address
- **WHEN** a priced endpoint resolves to `169.254.169.254` or `fd00:ec2::254`
- **THEN** the call fails when it connects, and no connection is made
- **Tests:** `tests/test_llm_transport_pinning.py::test_priced_endpoint_that_resolves_to_metadata_is_refused`

#### Scenario: Other cloud metadata forms
- **WHEN** an address is `100.100.100.200`, `192.0.0.192`, `fd20:ce::254`, or a NAT64 or 6to4 form of `169.254.169.254`
- **THEN** it is never local and a priced call to it is refused
- **Tests:** `tests/test_llm_transport_pinning.py::test_other_metadata_forms_are_never_local_or_allowed`

### Requirement: Host lookups are bounded and cached
The system SHALL wait at most `LOOKUP_TIMEOUT_SECONDS` for a host lookup and SHALL reuse an answer for `LOOKUP_CACHE_SECONDS`. A failed or timed-out lookup SHALL count as not local.

#### Scenario: Slow resolver
- **WHEN** the system resolver does not answer within the timeout
- **THEN** `resolves_to_local_only` returns `False` without waiting for the resolver
- **Tests:** `tests/test_llm_transport_pinning.py::test_slow_resolver_times_out_as_not_local`

#### Scenario: Repeated lookup
- **WHEN** the same host is checked twice within the cache time
- **THEN** the system resolver is asked once
- **Tests:** `tests/test_llm_transport_pinning.py::test_lookup_is_cached_per_host`

#### Scenario: A dead name does not block other hosts
- **WHEN** lookups for several names hang and more callers ask for one of them
- **THEN** that name is resolved once, its callers time out, and another host still resolves at once; a failed answer is reused for 5 s
- **Tests:** `tests/test_llm_transport_pinning.py::test_hung_hosts_do_not_starve_other_lookups`, `tests/test_llm_transport_pinning.py::test_failed_lookup_is_cached_briefly`

### Requirement: Private hosts run free only by an explicit choice
At `unit_cost_usd = 0`, the system SHALL run an `openai_compat` or `ollama` call only when every address is loopback, or every address is loopback, RFC 1918 or ULA and the admin set `free_local = true`. Otherwise it SHALL refuse with **Unknown cost**.

#### Scenario: LAN proxy without a price
- **WHEN** the `base_url` host resolves to `192.168.1.20`, `unit_cost_usd` is `0` and `free_local` is not set
- **THEN** the call and Connected Apps **Test** are refused with **Unknown cost**; with `free_local = true` or a price the call runs; a loopback host runs free without either
- **Tests:** `tests/test_llm_transport_pinning.py::test_private_endpoint_without_price_needs_an_explicit_free_choice`, `tests/e2e/test_j_pocket_onboarding.py::test_j_pocket_private_llm_host_needs_free_local`

### Requirement: Priced requests without a run check the monthly cap
The system SHALL check the workspace monthly cap (primary campaign) with the request price before each unit-priced (`unit_cost_usd`) LLM request that has no run (`ADR-016`). `verify_claims` SHALL refuse a `run_id` that is not a run of the workspace before any request.

#### Scenario: Free claim check near the monthly cap
- **WHEN** `verify_claims` runs on free claims with a priced `openai_compat` endpoint and the request would pass the monthly cap
- **THEN** `MonthlyCapReached` is raised before the request is sent
- **Tests:** `tests/test_spend_followups.py::test_priced_claim_check_without_a_run_checks_the_monthly_cap`

#### Scenario: Run of another workspace
- **WHEN** `verify_claims` gets the `run_id` of another workspace
- **THEN** it raises "Run … not found" before any request
- **Tests:** `tests/test_spend_followups.py::test_verify_claims_refuses_a_run_outside_the_workspace`

### Requirement: verify_claims ledger rows match who judged
The system SHALL record the Jev call of `verify_claims`, also when a later claim escalation raises. The summary row SHALL count only the claims that Jev or the deterministic check judged. Claim-escalation rows SHALL carry the draft as their entity.

#### Scenario: Escalation fails after Jev answered
- **WHEN** a Jev key and an LLM are set, and the escalation raises
- **THEN** `usage_ledger` keeps a `verify_claims` row with the Jev model and its cost
- **Tests:** `tests/test_spend_followups.py::test_jev_cost_is_recorded_when_an_escalation_fails`

#### Scenario: Jev reply without a cost
- **WHEN** Jev answers 200 without `usage.cost`, or with invalid JSON
- **THEN** the Jev row is recorded at the ceiling estimate (at least US$ 0.01) and `verify_claims` raises `UnknownLLMCost`
- **Tests:** `tests/test_spend_followups.py::test_jev_reply_without_cost_is_estimated_and_stops`

#### Scenario: Summary row counts its own verdicts
- **WHEN** the LLM judges every claim, or Jev judges one claim and the LLM the other
- **THEN** no `deterministic` row counts the LLM claims, and the Jev row counts one claim at the Jev cost
- **Tests:** `tests/test_spend_followups.py::test_verify_claims_summary_row_counts_only_its_own_verdicts`

#### Scenario: Escalation rows name the draft
- **WHEN** `verify_claims` escalates the claims of a draft
- **THEN** each escalation row has `entity_type = draft` and the draft id
- **Tests:** `tests/test_spend_followups.py::test_claim_escalation_rows_carry_the_draft`

### Requirement: Brief enrichment stops at the run cap
The system SHALL stop priced brief enrichment at the run cap without failing the brief: hydration keeps the fetched text without LLM enrichment and evidence extraction stops (`evidence_cap_reached`). The brief's own LLM call SHALL be checked against the cap like any priced call. A missing provider cost and the monthly cap SHALL stop the brief at once.

#### Scenario: Hydration at the run cap
- **WHEN** primary-document hydration with a priced endpoint reaches the run cap
- **THEN** no priced request is sent, the document keeps its fetched text as `hydrated` without `hydration_fallback`, and the brief goes on to its own call, which stops it with `BudgetCapReached` (two `budget.cap_reached` events)
- **Tests:** `tests/test_spend_followups.py::test_brief_hydration_at_the_run_cap_sends_no_priced_request`, `tests/test_m12_02_hydration_and_brief_depth.py::test_deep_evidence_extraction_budget_guard_and_prompt_truncation`

### Requirement: reports_real_cost selects the provider-cost path
The system SHALL send a call through the provider-cost path (cost from `usage.cost`) when the adapter declares `reports_real_cost`, whatever its class.

#### Scenario: Plugin that declares a real cost
- **WHEN** an adapter that is not `OpenRouterLLM` declares `reports_real_cost`
- **THEN** its row carries the provider cost and generation id
- **Tests:** `tests/test_spend_followups.py::test_reports_real_cost_routes_to_the_provider_cost_path`

#### Scenario: Registered plugin without a price
- **WHEN** a registered `llm` plugin other than `fake` declares neither `call_cost_usd()` nor `reports_real_cost`
- **THEN** `structured_call` raises `UnknownLLMCost` before any request
- **Tests:** `tests/test_spend_followups.py::test_registered_llm_plugin_without_a_price_is_refused`

### Requirement: A run blocked in the score stage stays blocked
The system SHALL send no `run.completed` event for a run that the run cap moved to `blocked(cap_reached)`.

#### Scenario: Run cap reached mid-score
- **WHEN** the run cap is reached while scoring
- **THEN** the run stays `blocked` and no `run.completed` event is sent
- **Tests:** `tests/test_spend_followups.py::test_cap_reached_mid_score_leaves_the_run_blocked`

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

### Requirement: Provider-cost requests check the caps first
The system SHALL check the run and monthly caps before each provider-cost structured call and before its JSON fallback, so that no call starts once spend has reached a cap (`ADR-016`). A call refused at the run cap SHALL leave a run that is not `running` in its status.

#### Scenario: Claim escalations near the monthly cap
- **WHEN** `verify_claims` escalates three claims through a provider-cost adapter and the second reply passes the monthly cap
- **THEN** `MonthlyCapReached` is raised and the third request is not sent
- **Tests:** `tests/test_spend_caps.py::test_provider_cost_requests_stop_at_the_monthly_cap`

#### Scenario: Provider-cost request at the run cap
- **WHEN** a running run is at its run cap and a provider-cost call starts
- **THEN** `BudgetCapReached` is raised, the run becomes `blocked(cap_reached)`, and no request is sent
- **Tests:** `tests/test_spend_caps.py::test_provider_cost_request_stops_at_the_run_cap`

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

### Requirement: The Jev call is in the ledger before any escalation
The system SHALL write the Jev row as soon as Jev answers, so the cap checks of the claim escalations that follow see its cost. A Jev request that timed out, lost its connection or got a cut-short or too large reply after it was sent, or got a 5xx reply SHALL be recorded at the ceiling estimate, because the provider may have done and billed the work. A 4xx reply or a refused connection writes no row.

#### Scenario: Jev reply takes spend to the cap
- **WHEN** the Jev reply takes the monthly spend to the cap and every claim needs an escalation
- **THEN** `MonthlyCapReached` is raised and no escalation is sent
- **Tests:** `tests/test_spend_caps.py::test_jev_cost_counts_before_the_first_escalation`

#### Scenario: Jev request that may be billed
- **WHEN** the Jev request times out or gets a 5xx reply
- **THEN** a Jev row is recorded at the ceiling estimate (at least US$ 0.01); a 4xx reply or a refused connection writes no row
- **Tests:** `tests/test_spend_caps.py::test_jev_request_that_may_be_billed_is_recorded`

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

### Requirement: DataForSEO is priced per task and capped before each task
The system SHALL treat `DataForSEOKeywordProvider.Settings.unit_cost_usd` as the price of one task of at most 1,000 keywords (default US$ 0.09, the live-endpoint price) and SHALL refuse a price of `0` or less. `lookup` SHALL send one task per 1,000 terms, check the run and monthly caps with that price before each task, and record one `usage_ledger` row per task (`units` = keywords in the task, `cost_usd` = the price) (`ADR-016`).

#### Scenario: A brief's lookup is billed as one task
- **WHEN** a 5-term lookup runs with a connection and a workspace
- **THEN** `usage_ledger` holds one row with `units = 5` and `cost_usd = 0.09`
- **Tests:** `tests/test_keyword_defects.py::test_five_terms_are_billed_as_one_task`, `tests/test_keyword_defects.py::test_default_price_is_one_live_task`

#### Scenario: A price of zero is refused
- **WHEN** `unit_cost_usd` is set to `0`
- **THEN** the plugin settings fail validation
- **Tests:** `tests/test_keyword_defects.py::test_zero_price_is_refused`

#### Scenario: The run cap is checked against the task price
- **WHEN** a run has US$ 0.05 of cap left and a lookup needs one task
- **THEN** `BudgetCapReached` is raised and no request is sent
- **Tests:** `tests/test_keyword_defects.py::test_run_cap_is_checked_against_the_task_price`

#### Scenario: Each task of a large batch checks the cap first
- **WHEN** 1,001 terms need two tasks and the run cap fits one
- **THEN** the first task runs and is recorded, and `BudgetCapReached` stops the second before its request
- **Tests:** `tests/test_keyword_defects.py::test_each_task_of_a_large_batch_checks_the_cap_first`

#### Scenario: Stored per-keyword prices are moved to the task price
- **WHEN** the migration `dataforseo_task_price` runs on `keyword_provider` rows of `dataforseo` that hold the old default `0.0005` (any decimal spelling)
- **THEN** their `unit_cost_usd` becomes `0.09`; a price the owner set to another value, and other plugins, stay as they are
- **Tests:** `tests/test_keyword_defects.py::test_migration_reprices_stored_per_keyword_prices`

#### Scenario: A task that was sent and failed is still recorded
- **WHEN** a task fails with HTTP 500, a timeout or a connection error after it was sent
- **THEN** `usage_ledger` holds one row at the task price; a request refused before it was sent (`UnsafeURLError`) leaves no row
- **Tests:** `tests/test_keyword_defects.py::test_a_task_sent_and_failed_is_still_ledgered`

#### Scenario: A run of another workspace is refused
- **WHEN** `lookup` gets a `run_id` that is not in the `workspace_id`
- **THEN** it raises before any request and records nothing
- **Tests:** `tests/test_keyword_defects.py::test_a_run_of_another_workspace_is_refused_before_the_request`

#### Scenario: The monthly cap counts the task about to run
- **WHEN** the month's spend plus the task price would pass `monthly_cap_usd`
- **THEN** `MonthlyCapReached` is raised and no request is sent
- **Tests:** `tests/test_keyword_defects.py::test_monthly_cap_counts_the_task_about_to_run`

#### Scenario: A workspace cannot underprice the operator's key
- **WHEN** a workspace sets `unit_cost_usd` below US$0.09 and keeps the default `base_url`
- **THEN** the task is checked against the caps and recorded at US$0.09; a custom `base_url` keeps the stored price
- **Tests:** `tests/test_keyword_defects.py::test_default_endpoint_cannot_be_underpriced`, `tests/test_keyword_defects.py::test_an_underpriced_default_endpoint_is_ledgered_at_the_floor`
