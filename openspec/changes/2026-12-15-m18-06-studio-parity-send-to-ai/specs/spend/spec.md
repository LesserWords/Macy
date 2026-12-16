# spend Delta Specification

## ADDED Requirements

### Requirement: AI action estimate and projected cap check
`engine.services` SHALL estimate an AI action from prompt length and the 90-day `usage_ledger` rate of the integrated vendor's rows with `cost_usd > 0`, with no LLM or network call. Before an integrated call, `check_monthly_budget(..., estimated_cost=1.5 × estimate)` SHALL refuse with `BUDGET_CAP_EXCEEDED` when month spend plus that reaches the monthly cap. The run cap does not apply. `unknown` and **Cost not tracked** need `confirm_unknown_cost` (`M18-06`, `ADR-016`).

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
