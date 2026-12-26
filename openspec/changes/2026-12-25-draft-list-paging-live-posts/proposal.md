# Proposal

**Plan Item:** none — issues #323 and #324
**Features:** `F08`, `F15`
**ADRs:** `ADR-044`

## Why

The published posts counts include posts that a publisher only saved as drafts. The draft list returns every draft in full, so a workspace with a few hundred ideas downloads megabytes on every reload.

## What Changes

- `GET /api/v1/publications` adds `live`: published posts that were not sent in draft mode. Home and Settings show it.
- `GET /api/v1/drafts` returns list fields only, 50 drafts by default, with `total`, `counts` and `heads`.
- Studio fetches more drafts only on **Show more**.

## Out of Scope

- The publication rows that ideas use to skip published topics (F08 AC3).
- The draft list that MCP and the weekly report use.

## Capabilities

### Modified Capabilities
- `admin-ui`: draft list paging and the published posts count.
