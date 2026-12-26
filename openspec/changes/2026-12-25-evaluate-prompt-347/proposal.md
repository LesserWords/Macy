# Proposal

**Plan Item:** none — bug #347
**Features:** `F14`
**ADRs:** `ADR-013`, `ADR-018`

## Why

`prompts/evaluate.md` called every evidence document verified. Since #296 an ingested source is stored as `not_fetched`, so the sentence is not true for it.

## What Changes

- The prompt says what each `fetch_status` means. A source that is `not_fetched`, or its missing date, never lowers the score or the verdict on its own. Gate 2 already shows its own warning.
- The live evaluation of cases 6 and 7 also uses ingested evidence: the good draft must pass, and the draft with an invented figure must not.

## Out of Scope

- The checks and the warning `sources_checked_by_macy` do not change.

## Capabilities

### Modified Capabilities
- `quality`: the judge knows where the text of each source came from.
