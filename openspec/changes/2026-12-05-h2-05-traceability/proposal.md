# Proposal

**Plan Item:** `H2-05` — Spec & ADR Traceability Check
**Issue:** #43
**Features:** `F20`, `F22`
**ADRs:** `ADR-020`, `ADR-038`, `ADR-039`

## Why

Scenario-to-test links and ADR-to-config claims were ticked by hand. ADR-038 and ADR-039 said Team turns `remote-mcp` on by default, but no engine code read `MACY_DEFAULT_CAPABILITIES`, so the Compose setting had no effect.

## What Changes

- `scripts/check_traceability.py` runs in `check.sh` and the CI `check` job.
- Every `#### Scenario` in a started OpenSpec change (one or more ticked tasks) needs a `- **Tests:** tests/<file>.py::<test>` line. Each ID must exist.
- ADRs can hold a `macy-claims` YAML block. The check compares `containers` and `remote_mcp_default` per tier with Compose. An unknown key or tier fails.
- `engine/capabilities/registry.py` reads `MACY_DEFAULT_CAPABILITIES` when a workspace has no stored capabilities. With the variable unset, behavior does not change.
- `ADR-038` and `ADR-039` get `macy-claims` blocks. Scenarios in the started `2026-12-05-*` changes get `Tests:` lines.

## Out of Scope

- Claims other than `containers` and `remote_mcp_default`.
- Branch protection (`H2-07`).

## Capabilities

### New Capabilities
- None.

### Modified Capabilities
- `tooling`: `check.sh` fails when a scenario names no existing test or an ADR claim does not match Compose.
