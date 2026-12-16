# Proposal

**Plan Item:** none — follow-ups from the reviews of #150, tracked in #152
**Features:** `F17`, `F22`
**ADRs:** `ADR-016`, `ADR-046`

## Why

The reviews of #150 left seven spend gaps:

1. `llm._check_caps` skips a priced request when there is no run. `verify_claims` on free claims then has only a US$ 0 monthly preflight.
2. When a claim escalation raises, the Jev call already paid is not recorded.
3. The `verify_claims` summary row counts claims the LLM judged and keeps the label `deterministic`.
4. Brief hydration stops on a reached run cap; brief evidence extraction degrades. ADR-016 does not say which is right.
5. `reports_real_cost` decides nothing: `structured_call` picks the OpenRouter path by adapter class.
6. A run cap reached in the score stage sends `run.completed` for a run that stays `blocked`.
7. Claim-escalation ledger rows lost the draft (`entity_id`).

## What Changes

- `_check_caps` checks the workspace monthly cap (primary campaign) before each priced request without a run.
- `verify_claims` records the Jev row in a `finally`, also when an escalation raises.
- The summary row counts only claims that Jev or the deterministic check judged. It is labelled Jev when Jev was called. It is not written when it has no claims and no cost.
- Rule (ADR-016): in a brief, a reached run cap stops priced enrichment without failing the brief. Hydration keeps the fetched text without LLM enrichment; evidence extraction stops (`evidence_cap_reached`). The brief's own priced call is checked against the cap as usual. A missing provider cost and the monthly cap stop the brief at once.
- `structured_call` routes by `reports_real_cost`: a plugin that declares it is sent through the provider-cost path.
- `_finish_run` sends no event when the run is no longer `running`.
- Parent review of #156: `verify_claims` refuses a `run_id` outside the workspace; a Jev reply without `usage.cost` gets the ceiling estimate and stops; a registered `llm` plugin without a price is refused.
- `structured_call` takes an optional `entity`; claim escalations pass the draft.

## Out of Scope

- A cap check before OpenRouter requests (no price is known before the call).
- Refusing priced requests in a workspace with no campaign (no cap exists to check).

## Capabilities

### Modified Capabilities
- `spend`: caps without a run, `verify_claims` rows, brief cap rule, routing by `reports_real_cost`, score-stage cap.
