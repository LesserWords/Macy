# Proposal

**Plan Item:** none — workspace isolation of shared sources
**Features:** `F04`, `F19`
**ADRs:** `ADR-009`, `ADR-022`, `ADR-037`, `ADR-043`

## Why

A shared industry-pack source (`workspace_id IS NULL`) is one row that every workspace reads. `ADR-009` isolates workspaces, so a choice of one workspace must not reach another.

## What Changes

- A workspace switches a shared source of its industry pack on or off for itself only. The choice is a row in the new table `workspace_source_overrides`.
- Any other edit of a shared source from a workspace is refused with `403 PERMISSION_DENIED`.
- The event of a switch of a shared source holds `"scope": "workspace"` in the values before and after.
- The `UPDATE` in `engine/db.py` matches only rows that the workspace owns.
- Each list of sources for a workspace applies its override: Settings, Home, run selection, new evidence searches for briefs and **Check all**.
- Studio shows a shared source without an **Edit** button, with the switch and a short reason.

## Out of Scope

- Rows written before this change. A shared source that is off for everyone stays off until the owner resets it (`docs/runbook.md`, **Reset shared sources**) or a workspace switches it on for itself.
- Documents that a run already collected from a source. They stay available as evidence, as for own sources.

## Capabilities

### Modified Capabilities
- `sources`: shared sources are read-only for a workspace, with an on/off override.
- `admin-ui`: the Sources screen shows shared sources as not editable; an admin edits only the sources of the own workspace.
