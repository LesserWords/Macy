# Proposal

**Plan Item:** none — bug fix #366
**Features:** `F16`
**ADRs:** `ADR-013`, `ADR-021`

## Why
A destination can answer `scheduled` to a publish that asked for a draft. Macy stored this as sent as a draft. The destination could then make the post live later, without a live decision in Macy. An answer that says the post is live is already refused.

## What Changes
- Macy refuses a `scheduled` answer to a draft request. The publish fails, and Studio shows the reason and the repair, after **Approve** and after **Publish**.
- **Approve & next** stays on the draft when its publish fails.
- `macy publish` prints the reason of a failed publish and ends with exit code 1. Before, it ended with 0.
- The publisher contract suite refuses a plugin that schedules a draft.
- A `scheduled` answer to a live request stays valid.
- The n8n guides describe the rule and the `publication.mode_changed` event.

## Out of Scope
- Macy cannot cancel the schedule in the destination. A person must do this.
- Publications that are already stored do not change.

## Capabilities

### Modified Capabilities
- `publishing`: a scheduled answer to a draft request is refused.

## Threat model
A post must not go live without a live decision (Gate 2, ADR-013). The answer of the destination is not trusted input. Tests cover a first draft publish and a draft publish of a live article.
