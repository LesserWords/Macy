# Proposal

**Plan Item:** none — follow-ups from the #156 re-review, tracked in #162
**Features:** `F17`
**ADRs:** `ADR-016`

## Why

1. The provider-cost path (`reports_real_cost`) checks no cap before a request. `verify_claims` sends one paid escalation per claim after a single US$ 0 preflight, so it can pass the run or monthly cap by N requests.
2. A plugin that declares `call_cost_usd()` but keeps no `calls_made` counter is recorded at US$ 0 and never trips a cap.
3. Any adapter that is not exactly a registered class (wrappers, subclasses, factory products) runs free.
4. `discover_plugins` scans entry points on every `structured_call`.
5. The ceiling estimate for a reply without a cost is tested only at its US$ 0.01 floor.
6. A Jev error reply writes no ledger row, and ADR-016 does not say why.

## What Changes

- Before each provider-cost request (the structured call and the JSON fallback), `structured_call` checks the run and monthly caps with a US$ 0.000001 estimate, so a request never starts past a cap.
- `structured_call` counts the requests it sends and charges `unit_cost_usd` for each. A plugin counter is not needed.
- Only `FakeLLM` and its subclasses run without a price. Every other adapter must declare `call_cost_usd()` or `reports_real_cost`, or it is refused as **Unknown cost**.
- The `llm` plugin lookup is cached per process.
- ADR-016 states that a Jev reply with a non-2xx status or a transport error is not recorded. The provider charges only answered requests.

## Out of Scope

- A per-model price estimate for the provider-cost path. The check stops requests at the cap; the provider cost is still recorded after the reply.

## Capabilities

### Modified Capabilities
- `spend`: caps before provider-cost requests, request counting, free adapters.
