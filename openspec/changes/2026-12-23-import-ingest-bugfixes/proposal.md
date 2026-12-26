# Proposal

**Plan Item:** none — bug fixes #295, #297, #298, #299, #319
**Features:** `F05`, `F07`, `F10`, `F18`, `F21`
**ADRs:** `ADR-013`, `ADR-017`, `ADR-034`, `ADR-037`

## Why

A research ingest replaces a stored document that has the same address. A draft import or an ingest counts as the campaign's newest run, so the weekly run cannot be re-run and its ideas can disappear from Content Ideas. Neither action leaves a full audit trail. Key rotation skips secrets it cannot decrypt and does not say so.

## What Changes

- An ingest looks up the canonical address, the same form that runs store. When a document has that address, the new research record links to it and the document does not change. The result lists those documents in `reused_document_ids`, with their statuses, and warns about each entry whose text was not stored or that cannot be scored. Draft import and adaptation name reused documents too.
- An ad-hoc run (draft import or research ingest) does not count as the latest run in the re-run check. Gate 1 lists the ideas of an ad-hoc run only when no other run has open ideas. The workspace status and the weekly report use the same rule.
- MCP scoring without a run ID uses a queued or running run, or else the newest run of any kind. It refuses a failed or blocked run instead of restarting it.
- An ad-hoc run belongs to the active campaign, not to the newest one (#319).
- A rejected imported draft leaves its own idea decided. The idea does not go back to Gate 1.
- An ingest is one transaction and emits `research.ingested`. An imported draft emits `draft.created` in the transaction that stores it.
- Role texts name the `admin` role and the `team-collab` rule.
- `rotate-key` names each skipped secret by workspace and port, and exits with an error when it skipped any.

## Out of Scope

- The two ad-hoc runs of one draft adaptation (#320).
- The fetch and date status that an ingested document gets (#296).
- A database migration: `runs.code_version` already marks an ad-hoc run.

## Capabilities

### Modified Capabilities
- `mcp-server`: an ingest keeps stored documents and is audited; tool texts match the approver rule.
- `runs`: an ad-hoc run does not block a re-run; scoring does not restart a stopped run; an ad-hoc run belongs to the active campaign.
- `approvals`: an ad-hoc run does not hide the weekly ideas.
- `quality`: a rejected import does not reopen its idea.
- `writing`: an imported draft emits `draft.created`.
- `integrations`: key rotation reports skipped secrets.
