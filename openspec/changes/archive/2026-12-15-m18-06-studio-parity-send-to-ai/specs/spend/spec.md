# spend Delta Specification

## ADDED Requirements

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
