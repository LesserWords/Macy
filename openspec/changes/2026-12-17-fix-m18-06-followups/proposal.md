# Proposal

**Plan Item:** none — follow-ups from the M18-06 reviews: #200, #201, #205, #207, #209, #212, #213, #215, #217, #219, #220
**Features:** `F15`, `F17`, `F20`
**ADRs:** `ADR-043`

## Why

The M18-06 reviews left small gaps in the delivery checks, Send to AI, the CLI and the docs. Each issue names one gap.

## What Changes

- `red_evidence.py` rejects red tests that fail on a raising stub or a missing object (#212).
- `check_traceability.py` checks scenarios per ticked slice (#213).
- Send to AI refuses older revisions before any LLM call; a save race gives `409 DRAFT_CHANGED` (#205).
- Accepting a proposal uses the stale rule of the list; locked drafts refuse proposals (#207).
- `macy integrations set` saves every port through the service: admin role and URL checks (#209).
- Draft Studio sends a change request on one chosen passage (#200).

## Out of Scope

- Send to AI for an image prompt (#211).

## Capabilities

### Modified Capabilities
- `tooling`: red evidence failure kinds, traceability per slice.
- `writing`: AI actions on the latest revision only.
- `mcp-server`: one stale rule for proposals; no proposals on locked drafts.
- `integrations`: CLI saves through the service.
