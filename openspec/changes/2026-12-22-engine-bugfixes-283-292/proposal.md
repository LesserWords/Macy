# Proposal

**Plan Item:** none — bug fixes #283, #287, #288, #291, #292
**Features:** `F01`, `F04`, `F05`, `F06`, `F07`, `F09`
**ADRs:** `ADR-029`, `ADR-043`, `ADR-046`

## Why

A run reads the shared sources of every industry pack. A capability save can undo a colour save. Some admin writes record a stale value in the audit log. A re-pointed app link tells the old parent nothing. Scoring drops the name of a shared source.

## What Changes

- A run reads the workspace's sources and the shared sources of its own pack only. On an instance with several packs, a run reads fewer sources than before.
- A capability save writes only the `enabled_capabilities` key.
- A source edit, a webhook save or delete, and a capability change read the stored row with a row lock in the write transaction.
- A re-pointed app link records a "cleared" event in the previous parent.
- Scoring joins shared sources to their documents.

## Out of Scope

- A setting that opts a workspace in to another pack's sources.
- Studio changes.
- Shared sources with one domain in two packs. A domain holds one shared row, and the last seeded pack owns it, so the other pack's runs no longer read it.

## Capabilities

### Modified Capabilities
- `sources`: run scope by pack, and a source edit keeps a concurrent switch-off.
- `capabilities`: one-key write and a current `before`.
- `webhooks`: a current `before`.
- `integrations`: the previous parent learns of a re-point.
- `scoring`: the name of a shared source.
