## ADDED Requirements

### Requirement: Opt-in remote-mcp capability plugin
`RemoteMcpCapability` (`remote-mcp`) SHALL be registered under `macy.capabilities` with `always_enabled = False` and `default_enabled = False` so Solo Pocket and `--stateless` `stdio` users remain unaffected unless `remote-mcp` is explicitly enabled (`ADR-029`, `ADR-038`).

#### Scenario: remote-mcp is discovered but disabled by default
- **WHEN** `discover_capabilities()` runs or `get_enabled_capabilities()` evaluates a workspace without explicit `remote-mcp` activation
- **THEN** `remote-mcp` is present in `discover_capabilities()` with `default_enabled = False` and excluded from default active capabilities
