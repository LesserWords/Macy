# Proposal

**Plan Item:** none — bug fix #329
**Features:** `F12`, `F19`
**ADRs:** `ADR-020`, `ADR-037`, `ADR-047`

## Why

A stored brief can name a format that no format pack has. Macy refuses to write, revise or check it. Studio has no repair, and the refusal names the CLI and MCP repair on every surface.

## What Changes

- The services raise one typed refusal. CLI, MCP and the API each add their own repair.
- `regenerate_brief` accepts `format_slug`, an installed format pack.
- The idea brief view lists the installed formats when the stored one is unknown.
- The **Brief** tab offers these formats and keeps **Revise** and **Write draft** off.

## Out of Scope

- A format choice for a brief with a known format.
- A format pack that is installed but invalid: the refusal names the problem of the pack.

## Capabilities

### Modified Capabilities
- `writing`: the refusal of an unknown stored format.
- `admin-ui`: the format choice in the Brief tab.
