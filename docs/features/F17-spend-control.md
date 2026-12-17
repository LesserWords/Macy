# F17 — Spend control and cost visibility

**Status:** Implemented · **Milestone:** M0 (ledger), M1 (guard), M4 (cost view) · **Plan items:** M0-07, M1-10, M4-07 · **ADRs:** 016, 023 · **OpenSpec capability:** `spend`

## User story
As an owner, I set monthly and per-run spending limits, and I can see what each run and each article cost, so I never get a surprise bill.

## Scope
- In:
  - `usage_ledger` writes for every LLM and paid API call;
  - budget guard before each call and at each stage boundary;
  - caps UI (in F02);
  - spend-to-date view;
  - cost per run and per article;
  - `budget.cap_reached` event.
- Out: billing, invoices.

## Acceptance criteria
- **AC1** WHEN any LLM or paid API call completes, THEN a `usage_ledger` row is written with vendor, model or endpoint, units or tokens, `cost_usd` (from `usage.cost` for OpenRouter, from the plugin's unit price otherwise), stage and `run_id`.
- **AC2** WHEN the next call would push the run's cost over `run_cap_usd`, THEN it is not made: the run becomes `blocked(cap_reached)` and a `budget.cap_reached` event is emitted.
- **AC3** WHEN the month's spend for the workspace reaches `monthly_cap_usd`, THEN new runs (scheduled or manual) are refused with a clear message.
- **AC4** WHEN a blocked run's cap is raised, THEN the run can be resumed from its current stage.
- **AC5** WHEN the owner opens the cost view, THEN spend-to-date against the caps, cost per run, and cost per published article are shown.
- **AC6** Pilot target: the cost per published article is under $5 and visible.
- **AC7 (`M18-06` S4, #133)** WHEN a member runs a Send to AI action on the integrated target, THEN `budget.check_monthly_budget(..., estimated_cost=1.5 × estimate)` refuses it with `402 BUDGET_CAP_EXCEEDED` before any LLM call if month spend plus that projection reaches `monthly_cap_usd`. Nothing is held, and the run cap does not apply (an action has no run). The run uses `reasoning_effort="high"`, and the estimate does not count reasoning tokens, so the real cost can be higher than the projection (#205).
- **AC8 (`M18-06` S5, #134)** WHEN a member runs a Send to AI action on the local target, THEN the projected cap check of AC7 does not apply: the run is US$ 0 (vendor `custom`). A local app with `unit_cost_usd` above 0 is refused at save and when the adapter is built, so a local run is always free.
- **AC9 (`M18-06` S9, #138)** WHEN a member regenerates or revises a brief, or writes a draft from the Brief tab, THEN the estimate uses the 90-day paid rate of the `brief` (or `write`) stage and the median output tokens of earlier rows, and the same projected check (1.5 × estimate) refuses it before any call at the monthly cap. An unknown or untracked cost needs **Send without an estimate**. Search API costs of a regeneration are not in the estimate, and the preview says so. The write estimate counts the write template and the brief only; the writer also sends brand and evidence context, so the real cost can be higher, and the panel says so. The brief and the draft are metered on the idea's run, so its run cap (`run_cap_usd`, same 1.5 × margin) also refuses them before any call.

## Data
`usage_ledger`, `runs.cost_usd`, `campaigns` caps

## Interfaces
- `budget.check(run, estimate)`
- `budget.record(...)`
- `services.cost_summary()`

## Tests
| Seam | Test | E2E |
|---|---|---|
| core | Guard boundaries (Hypothesis on amounts; numeric exactness) | — |
| pipeline | Fake LLM with a fixed cost → blocked at the cap; resume after the cap is raised | — |
| UI | Caps set in J1; live suite aborts above its cap | J1, all live journeys |

## Dependencies
F02, M0-07
