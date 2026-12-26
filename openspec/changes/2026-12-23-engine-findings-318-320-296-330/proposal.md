# Proposal

**Plan Item:** none — bug fixes #318, #320, #296 and lines of #330
**Features:** `F06`, `F07`, `F14`, `F18`, `F21`
**ADRs:** `ADR-008`, `ADR-016`, `ADR-017`, `ADR-034`

## Why

A webhook delete can collide with an event or a second delete. One adaptation makes two runs. An ingested document says that Macy fetched and dated it. Small findings remain from two earlier reviews.

## What Changes

- A webhook delete and an event of the same workspace wait for each other; a webhook save does not.
- One adaptation is one run. It checks the source addresses before any spend and stores each source once.
- An ingested document has `fetch_status = not_fetched`, `date_status = unverified` and no invented date. Gate 2 warns about it and no other check fails because of it.
- A blocked ad-hoc run says why it cannot be re-run. An unknown stored format names the repair.
- `macy dedupe-documents` merges documents that an older ingest stored under a non-canonical address.

## Out of Scope

- The Studio format chooser (#329).
- A change to documents that an earlier ingest stored as fetched.

## Capabilities

### Modified Capabilities
- `integrations`: webhook delete is safe under concurrency.
- `writing`: one adaptation, one run.
- `quality`: a source that Macy did not fetch is a warning.
- `runs`: a clear re-run refusal.
- `research`: clean-up of duplicate documents.
