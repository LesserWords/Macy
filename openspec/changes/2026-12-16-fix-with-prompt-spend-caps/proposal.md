# Proposal

**Plan Item:** none — found in the review of #163, tracked in #171
**Features:** `F09`, `F17`
**ADRs:** `ADR-016`

## Why

1. `score_record_with_prompt` and `synthesize_brief_with_prompt` call `structured_call` without a connection or workspace.
2. Without them, `structured_call` checks no run or monthly cap and writes no `usage_ledger` row.
3. With no adapter given, the call goes to the default provider-cost adapter. So an exported function can send a priced request that no cap or ledger covers. This breaks `ADR-016`.

## What Changes

- Both functions take keyword-only `conn`, `workspace_id` and `run_id` and pass them to `structured_call`. A call with them goes through the same cap checks and ledger rows as `score_record` and `brief`.
- Before any request, both functions refuse a priced adapter (a unit price above `0`, or `reports_real_cost`) when `conn` or `workspace_id` is missing. They also refuse a `run_id` that is not in the workspace. They raise `UnmeteredLLMCall`.
- A free adapter (`FakeLLM`, or a local endpoint at price `0`) still runs without a connection.
- The live evals for scoring, briefs and writing pass a test-database workspace, so their scoring and brief calls are recorded. They skip when `TEST_DATABASE_URL` is not set. Their writer calls, and the live evaluate and rewrite evals, are not recorded yet (see Out of Scope).

## Out of Scope

- Other functions that call `structured_call` without a connection (`write_draft_with_prompt`, `rewrite_draft`, `evaluate`, and `structured_call` itself). They are reported as a follow-up in the PR.
- A cap on the live evals. Their workspace has no campaign; the OpenRouter key's spending limit applies.

## Capabilities

### Modified Capabilities
- `spend`: the `*_with_prompt` helpers are capped and recorded, or refused.
