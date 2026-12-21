# Proposal

**Plan Item:** `H1-07` — Docs, ADR Status, OpenSpec Archive & Web CI Sync
**Issue:** #38
**Features:** `F19`, `F20`, `F22`
**ADRs:** `ADR-036`, `ADR-039`

## Why

CI never type-checked or tested `web/`. ADR-039 listed 5 Team containers (the stack runs 7) and ADR-036 named `shadcn/ui`, which the SPA does not use. `M15.md` still said *Planned*. Two merged OpenSpec changes (`m12`, `m15-02`) were not archived.

## What Changes

- CI job `web`: `npm --prefix web ci`, `typecheck`, `test`.
- ADR-039 Tier 2 / Tier 3 rows list the real services; ADR-036 names Tailwind CSS and `lucide-react`.
- `M15.md` status *In progress*; `docs/README.md` plan line synced.
- Archive `2026-11-30-m12-theme-pool-and-research-depth` and `2026-12-04-m15-02-web-home-and-ideas` (specs synced).
- `tests/test_h1_07_docs_and_ci_sync.py` ties these docs to `compose.team.yaml`, `ci.yml`, and `openspec/changes/`.

## Out of Scope

- Publishing private advisories (product owner, needs repository security access).

## Capabilities

### New Capabilities
- None.

### Modified Capabilities
- `tooling`: CI type-checks and tests the web SPA.
