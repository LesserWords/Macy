# capabilities Delta Specification

## ADDED Requirements

### Requirement: Default-disabled opt-in capability plugins for zero-bloat Solo Pocket
`CapabilityManifest` SHALL support `default_enabled: bool = True` so opt-in multi-user plugins such as `team-collab` (`default_enabled = False`) are discovered in `macy.capabilities` without activating automatically in Solo Pocket (`pocket_free` / `local_ollama`) or workspaces with unset `enabled_capabilities` (`ADR-029`, `ADR-030`, `ADR-037`, `F22`).

#### Scenario: team-collab capability stays disabled by default until explicitly enabled
- **WHEN** `discover_capabilities()` runs or `get_enabled_capabilities()` evaluates a workspace where `enabled_capabilities` is unset (or bootstrapped via Solo Pocket defaults)
- **THEN** `team-collab` is present in `discover_capabilities()` with `default_enabled = False`, omitted from default active capabilities, and activated only when explicitly included in `set_enabled_capabilities`
