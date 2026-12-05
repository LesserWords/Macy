# operations Delta Specification

## ADDED Requirements

### Requirement: CI boots the deployed Compose shapes and verifies route ownership
CI SHALL boot the Team stack and the Pocket `--profile mcp` stack, SHALL fail when any service is not healthy, and SHALL fail when a public route is not answered by the service that `ADR-041` assigns to it (`ADR-039`, `F20`).

#### Scenario: Misrouted Studio route is reported
- **WHEN** Caddy sends `/oauth/*`, `/api/*`, or `/studio/` to Streamlit
- **THEN** `scripts/stack_smoke.py team` names each misrouted probe and exits non-zero

#### Scenario: MCP that does not boot is reported
- **WHEN** the `mcp` container restarts or does not answer `POST /mcp` with `401` and `WWW-Authenticate`
- **THEN** the boot or probe step fails and the job prints the service logs

#### Scenario: ADR-041 topology passes
- **WHEN** every route is answered by its `ADR-041` service
- **THEN** all probes pass and the script exits zero
