# Proposal

**Plan Item:** none — bug fix #316
**Features:** `F04`
**ADRs:** `ADR-043`

## Why

A shared source is one row per domain for the whole instance. When two industry packs list the same domain, the pack seeded last takes the row and the other pack loses the source.

## What Changes

- A shared source is unique per industry pack and domain. A workspace source stays unique per workspace and domain.
- A migration replaces the unique constraint with two partial unique indexes. It keeps all rows.
- Seeding a pack creates or updates the pack's own row.

## Capabilities

### Modified Capabilities
- `sources`: one shared source per pack and domain.
- `access`: the uniqueness invariant names the new indexes.
