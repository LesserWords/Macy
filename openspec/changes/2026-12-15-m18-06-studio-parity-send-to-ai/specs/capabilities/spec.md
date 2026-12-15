# capabilities Delta Specification

## ADDED Requirements

### Requirement: M18-06 services have a role and an owning capability
Every service and MCP tool added by `M18-06` SHALL have an `ACTION_ROLES` entry and SHALL be listed in one capability manifest, as in the placement table of the `M18-06` design. Brief AI actions, brief view, re-run stage and the campaign estimate SHALL belong to `editorial-pipeline`; draft AI actions, proposals, image slots and the publications list SHALL belong to `core-compliance` (`M18-06`, `ADR-042`).

#### Scenario: Every new service is placed
- **WHEN** the test lists the `M18-06` services and MCP tools
- **THEN** each one has an `ACTION_ROLES` entry and appears in exactly one capability manifest
- **Tests:** `tests/test_m18_06_placement.py::test_new_services_have_role_and_capability`

#### Scenario: Capability off
- **WHEN** `editorial-pipeline` is off and a member regenerates a brief or re-runs a stage through the API, MCP or CLI
- **THEN** each surface fails with `CapabilityDisabled` before any LLM call or write
- **Tests:** `tests/test_m18_06_placement.py::test_brief_actions_need_editorial_pipeline`
