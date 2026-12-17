# capabilities Delta Specification

## ADDED Requirements

### Requirement: M18-06 services have a role, and only pipeline services a capability
Every service added by `M18-06` SHALL have an `ACTION_ROLES` entry. `build_brief_ai_action`, `run_brief_ai_action`, `get_brief_for_idea`, `rerun_stage` and `estimate_campaign_cost` SHALL be `editorial-pipeline` manifest `services`. Draft AI actions, proposals, image slots and `list_publications` are core: no manifest `services` entry; their MCP tools go in `core-compliance` `mcp_tools`. `build_ai_action` and `run_ai_action` SHALL reject brief kinds (`M18-06`, `ADR-042`).

#### Scenario: Every new service is placed
- **WHEN** the test lists the `M18-06` services
- **THEN** each has an `ACTION_ROLES` entry; the pipeline services map to `editorial-pipeline` in `ACTION_CAPABILITY`; the core services are absent from it; and `tests/test_m16_01_capability_enforcement.py` still passes
- **Tests:** `tests/test_m18_06_placement.py::test_new_services_have_role_and_capability`, `tests/test_m16_01_capability_enforcement.py::test_every_owned_service_has_one_capability_entry`

#### Scenario: Capability off
- **WHEN** `editorial-pipeline` is off and a member previews or runs a brief AI action or re-runs a stage through the API, or regenerates a brief through the CLI (`brief --force`) or MCP (`macy_get_editorial_brief`)
- **THEN** each surface fails with `CapabilityDisabled` before any LLM call or write
- **Tests:** `tests/test_m18_06_brief.py::test_m18_06_brief_actions_need_editorial_pipeline`, `tests/test_m18_06_runs.py::test_rerun_stage_needs_editorial_pipeline`

#### Scenario: Brief kind sent to the draft service
- **WHEN** a caller passes `regenerate_brief` to `build_ai_action` or `run_ai_action`
- **THEN** the call fails with a validation error that names `build_brief_ai_action`
- **Tests:** `tests/test_m18_06_placement.py::test_draft_action_rejects_brief_kind`
