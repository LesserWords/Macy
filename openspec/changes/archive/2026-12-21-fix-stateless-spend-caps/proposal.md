# Proposal

**Plan Item:** none — follow-up of #171 / #183, tracked in #194
**Features:** `F09`, `F17`
**ADRs:** `ADR-016`, `ADR-034`

## Why

1. `write_draft_with_prompt`, `rewrite_draft` and `evaluate` call `structured_call` without a connection when the caller passes none.
2. `structured_call` skips the cap checks and the `usage_ledger` row whenever `conn` is `None`.
3. `adapt_draft_stateless` (`offline=False`) sends priced OpenRouter requests from the CLI and the stateless MCP tool with no workspace. This breaks `ADR-016`.

## What Changes

- `structured_call` refuses a priced adapter with `UnmeteredLLMCall` before any request when `conn` or `workspace_id` is missing.
- `write_draft_with_prompt` and `evaluate` take keyword-only `conn`, `workspace_id` and `run_id`. The three helpers resolve their adapter through `llm.metered_adapter`, so a `run_id` outside the workspace is also refused.
- Stateless adapt runs only on the free fake LLM. `offline=False` raises `UnmeteredLLMCall` before any request; a priced adapt runs in a workspace.
- The live writer, evaluate and rewrite evals pass the `live-eval` ledger.

## Out of Scope

- A cap on the live evals. Their workspace has no campaign; the OpenRouter key's spending limit applies.

## Capabilities

### Modified Capabilities
- `spend`: every priced LLM request has a connection and a workspace, or it is refused.
