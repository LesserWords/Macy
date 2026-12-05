# Proposal

**Plan Item:** `H2-02` — Deployed-Shape Smoke Test in CI
**Issue:** #43
**Features:** `F20`, `F21`, `F22`
**ADRs:** `ADR-039`, `ADR-041`

## Why

CI job `compose-config` only parses Compose YAML. No check boots the Team or Pocket stack, so a crashing MCP container, Caddy routes that send OAuth and API calls to Streamlit, and a worker that exits at once all reached `dev` unnoticed.

## What Changes

- **Probe script:** `scripts/stack_smoke.py` probes each public route and checks that the `ADR-041` service answered it (Team), or that MCP is healthy and challenges with `401` (Pocket).
- **CI job `stack-smoke`:** Boots `compose.team.yaml` and `compose.pocket.yaml --profile mcp` with `--wait`, runs the probes, prints status and logs, and fails when any boot or probe step fails.
- **Non-blocking until `H1-04`:** The job uses `continue-on-error: true`. `H1-04` removes it; `H2-07` makes the job required.

## Out of Scope

- Fixing the defects the job reports (`H1-04`).

## Capabilities

### New Capabilities
- None.

### Modified Capabilities
- `operations`: CI boots the deployed Compose shapes and verifies service health and route ownership.
