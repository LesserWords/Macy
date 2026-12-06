# capabilities Delta Specification

## ADDED Requirements

### Requirement: Opt-in remote MCP service profile in Solo Pocket
`infra/compose.pocket.yaml` SHALL gate its `mcp` service behind `profiles: ["mcp"]` so Solo Pocket launches only `db` and `macy` by default (`ADR-030`, `ADR-039`, `F22`).

#### Scenario: Solo Pocket starts without an extra MCP container unless requested
- **WHEN** a solo user inspects or runs `infra/compose.pocket.yaml` without `--profile mcp`
- **THEN** only `db` and `macy` services are active by default
