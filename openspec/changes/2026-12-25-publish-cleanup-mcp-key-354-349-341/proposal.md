# Proposal

**Plan Item:** none — bug fixes #354, #349, #341 and one line of #353
**Features:** `F16`, `F07`, `F22`
**ADRs:** `ADR-021`, `ADR-003`, `ADR-030`, `ADR-039`

## Why

A publisher can answer `draft` or `scheduled`, but the database refuses that status, so the post exists and Macy records nothing. The clean-up of duplicate documents skips most old copies, and it can drop facts. The `mcp` service cannot read a stored credential.

## What Changes

- An answer of `draft` or `scheduled` is stored as published in draft mode, so Studio shows **Sent as draft**. The planned time goes to `scheduled_at`. No migration.
- The publish events hold the requested mode and the answered status, so a live decision leaves a trace.
- `macy publish` says when the post is not live.
- `macy dedupe-documents` compares an old ingested document as not fetched and without its invented date.
- It skips two records of one run when their facts, entities or summary differ. The dry run names the reason.
- The MCP process reads the stored instance key and never creates it. Stateless and demo MCP need no key.
- The unused `scheduled` branches of two publishers are gone.

## Out of Scope

- The `scheduled` value in the database check of `publications.mode`.
- A correction of the status of documents that an older ingest stored (#348).
- Other `macy` commands that read a stored credential.

## Capabilities

### Modified Capabilities
- `publishing`: an answer that is not live is stored and does not read as live.
- `research`: the clean-up merges old copies and keeps facts.
- `operations`: the MCP process reads the instance key.
