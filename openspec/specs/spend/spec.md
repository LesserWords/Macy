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
