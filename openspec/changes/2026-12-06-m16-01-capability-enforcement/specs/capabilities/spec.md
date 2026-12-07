# capabilities Delta Specification

## ADDED Requirements

### Requirement: Capability flags are an authorization boundary in services
The system SHALL map every service that an optional capability manifest owns to that capability in one table built from the manifests, SHALL check the capability in the same step as the role check before any work, and SHALL raise `CapabilityDisabled` (a `PermissionError`) when the workspace has the capability off (`ADR-042`, `F22`).

#### Scenario: Owned services need one map entry
- **WHEN** a capability manifest lists a service it owns
- **THEN** the service has exactly one `ACTION_CAPABILITY` entry naming that capability, and an `ACTION_ROLES` entry; core services have no entry
- **Tests:** `tests/test_m16_01_capability_enforcement.py::test_every_owned_service_has_one_capability_entry`

#### Scenario: Capability off denies even an admin before work
- **WHEN** an admin calls any owned service in a workspace that has its capability off
- **THEN** the call fails with `CapabilityDisabled` before any database write, model call, or HTTP fetch
- **Tests:** `tests/test_m16_01_capability_enforcement.py::test_admin_is_denied_every_owned_service_when_capability_is_off`, `tests/test_m16_01_capability_enforcement.py::test_capability_on_does_not_deny_owned_services`

#### Scenario: Every surface reports the same refusal
- **WHEN** the Studio API or an MCP tool reaches a service whose capability is off
- **THEN** the Studio API returns `403` with code `CAPABILITY_DISABLED` and MCP returns `CAPABILITY_DISABLED`
- **Tests:** `tests/test_m16_01_capability_enforcement.py::test_studio_api_returns_403_capability_disabled`, `tests/test_m16_01_capability_enforcement.py::test_mcp_maps_capability_disabled`
