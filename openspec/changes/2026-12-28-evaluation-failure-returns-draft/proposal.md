# Proposal

**Plan Item:** none — bug fix
**Features:** `F14`
**ADRs:** `ADR-002`

## Why
An evaluation moves the draft from `draft` to `evaluating` and saves that at once. When a later step fails, nothing moves the draft back. The AI service can be down, the spend cap can be reached, or the answer can be bad. The draft then refuses a new evaluation and refuses edits for good.

## What Changes
- When an evaluation stops with an error before its final status is saved, the draft goes back to `draft`. This includes an interrupt from the keyboard.
- The move back only applies to a draft that is still `evaluating`, so a saved result stays.
- If the database connection is lost too, Macy keeps the first error and logs the draft that stays `evaluating`.

## Out of Scope
- A process that is killed, or a database connection that is lost, during an evaluation. The draft stays `evaluating`.
- Drafts that are already stuck before this fix.

## Capabilities

### Modified Capabilities
- `quality`: a failed evaluation returns the draft to `draft`.

## Threat model
No new input and no new permission. The move back uses the same workspace-scoped status change as the move forward.
