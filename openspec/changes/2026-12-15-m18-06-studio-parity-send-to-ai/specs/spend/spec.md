# spend Delta Specification

## ADDED Requirements

### Requirement: AI action estimate and reservation
`engine.services` SHALL estimate an AI action from the prompt length and the workspace `usage_ledger` rate for the stage and model, with no LLM or network call. An integrated action SHALL reserve 1.5 × the estimate against the caps before the call, SHALL refuse with `BUDGET_CAP_EXCEEDED` past a cap, and SHALL need `confirm_unknown_cost` when the estimate is `unknown` (`M18-06`, `ADR-016`, `ADR-047`).

#### Scenario: Reservation blocks an action near the cap
- **WHEN** a workspace has US$ 0.02 left this month and an integrated action is estimated at US$ 0.03
- **THEN** the action is refused with `BUDGET_CAP_EXCEEDED` before any LLM call, and no `usage_ledger` row is written
- **Tests:** `tests/test_m18_06_ai_actions_integrated.py::test_reservation_blocks_near_cap`

#### Scenario: No history
- **WHEN** a workspace has no `usage_ledger` rows for the stage
- **THEN** the preview says `unknown`, and the integrated action runs only with `confirm_unknown_cost: true`
- **Tests:** `tests/test_m18_06_ai_actions.py::test_unknown_estimate_needs_confirm`
