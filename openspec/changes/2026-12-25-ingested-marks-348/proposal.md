# Proposal

**Plan Item:** none — bug fix #348
**Features:** `F07`, `F14`
**ADRs:** `ADR-003`, `ADR-021`

## Why

Before #296 an ingest stored each document as fetched and verified, although Macy fetched nothing. A draft that cites such a document gets no warning at Gate 2.

## What Changes

- `macy correct-ingested-documents` marks these documents as not fetched and unverified.
- It removes `published_at` only when the date is the ingest time, within five minutes.
- It is a dry run without `--apply`. Each workspace has its own transaction.
- It uses the rule that `macy dedupe-documents` uses to compare copies. The rule is in one place.

It is an own command and not an option of `dedupe-documents`. That command deletes documents, and this one changes only three fields. A person can apply one without the other.

## Out of Scope

- A migration. The correction runs once, when the operator decides.
- The date in the payload of old research records.
- Stored quality reports. The next evaluation shows the warning.

## Capabilities

### Modified Capabilities
- `research`: an operator can correct the marks of old ingested documents.
