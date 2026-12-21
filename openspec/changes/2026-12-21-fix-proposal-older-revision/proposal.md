# Proposal

**Plan Item:** none — found in the review of the M18-06 follow-ups (#207, #205), tracked in #221
**Features:** `F21`
**ADRs:** `ADR-047`

## Why

1. `macy_propose_draft_edit` stores a proposal on a draft that is not the latest revision. Accept can never save it and fails with `DRAFT_CHANGED`, which names the wrong reason.
2. An accept that loses the save race returns `409 DRAFT_CHANGED` with the AI-action hint "Run the action again". That hint does not fit a chat proposal.

## What Changes

- Proposing on, or accepting for, a draft that is not the latest revision of its brief is refused, with the check that AI actions use. Nothing is stored or saved.
- An accept that loses the save race keeps `409 DRAFT_CHANGED` and gets its own hint: reload, compare and accept again.

## Capabilities

### Modified Capabilities
- `mcp-server`: proposals need the latest revision; the proposal conflict has its own hint.
