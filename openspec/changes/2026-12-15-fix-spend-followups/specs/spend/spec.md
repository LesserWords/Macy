# spend Delta Specification

## ADDED Requirements

### Requirement: Priced requests without a run check the monthly cap
The system SHALL check the workspace monthly cap (primary campaign) with the request price before each priced LLM request that has no run (`ADR-016`).

#### Scenario: Free claim check near the monthly cap
- **WHEN** `verify_claims` runs on free claims with a priced `openai_compat` endpoint and the request would pass the monthly cap
- **THEN** `MonthlyCapReached` is raised before the request is sent
- **Tests:** `tests/test_spend_followups.py::test_priced_claim_check_without_a_run_checks_the_monthly_cap`

### Requirement: verify_claims ledger rows match who judged
The system SHALL record the Jev call of `verify_claims`, also when a later claim escalation raises. The summary row SHALL count only the claims that Jev or the deterministic check judged. Claim-escalation rows SHALL carry the draft as their entity.

#### Scenario: Escalation fails after Jev answered
- **WHEN** a Jev key and an LLM are set, and the escalation raises
- **THEN** `usage_ledger` keeps a `verify_claims` row with the Jev model and its cost
- **Tests:** `tests/test_spend_followups.py::test_jev_cost_is_recorded_when_an_escalation_fails`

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
- **THEN** no priced request is sent, the document keeps its fetched text as `hydrated` without `hydration_fallback`, and the brief stops at its own call with `BudgetCapReached`
- **Tests:** `tests/test_spend_followups.py::test_brief_hydration_at_the_run_cap_sends_no_priced_request`, `tests/test_m12_02_hydration_and_brief_depth.py::test_deep_evidence_extraction_budget_guard_and_prompt_truncation`

### Requirement: reports_real_cost selects the provider-cost path
The system SHALL send a call through the provider-cost path (cost from `usage.cost`) when the adapter declares `reports_real_cost`, whatever its class.

#### Scenario: Plugin that declares a real cost
- **WHEN** an adapter that is not `OpenRouterLLM` declares `reports_real_cost`
- **THEN** its row carries the provider cost and generation id
- **Tests:** `tests/test_spend_followups.py::test_reports_real_cost_routes_to_the_provider_cost_path`

### Requirement: A run blocked in the score stage stays blocked
The system SHALL send no `run.completed` event for a run that the run cap moved to `blocked(cap_reached)`.

#### Scenario: Run cap reached mid-score
- **WHEN** the run cap is reached while scoring
- **THEN** the run stays `blocked` and no `run.completed` event is sent
- **Tests:** `tests/test_spend_followups.py::test_cap_reached_mid_score_leaves_the_run_blocked`
