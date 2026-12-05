# tooling Delta Specification

## ADDED Requirements

### Requirement: CI checks the web SPA
CI SHALL install, type-check, and test `web/` on every push and pull request (`ADR-036`, `F19`).

#### Scenario: Type error in the SPA
- **WHEN** a change adds a TypeScript error under `web/src`
- **THEN** the `web` CI job fails

#### Scenario: Docs drift from the Team stack
- **WHEN** `infra/compose.team.yaml` gains or loses a service and ADR-039 is not updated
- **THEN** `test_adr_039_team_tier_counts_the_team_compose_services` fails
