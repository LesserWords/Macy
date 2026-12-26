# tooling Delta Specification

## ADDED Requirements

### Requirement: Scenarios in started changes name existing tests
`scripts/check_traceability.py` SHALL fail when a `#### Scenario` in an OpenSpec change with one or more ticked tasks has no `- **Tests:**` line, or names a `tests/<file>.py::<test>` ID that does not exist (`ADR-020`).

#### Scenario: Scenario without a Tests line
- **WHEN** a started change has a scenario with no `Tests:` line or a missing test ID
- **THEN** the check reports the spec file and scenario title and fails
- **Tests:** `tests/test_h2_05_traceability.py::test_scenario_check_finds_missing_tests`, `tests/test_h2_05_traceability.py::test_repo_scenarios_name_existing_tests`

### Requirement: ADR claims match Compose and engine config
`scripts/check_traceability.py` SHALL compare each ADR `macy-claims` block with the tier Compose file: `containers` (services without profiles) and `remote_mcp_default`. It SHALL fail on a mismatch, an unknown key or tier, or a `true` default that no engine code reads (`ADR-038`, `ADR-039`).

#### Scenario: Claim does not match Compose
- **WHEN** an ADR claims a container list or `remote-mcp` default that Compose does not give
- **THEN** the check fails and names the ADR and claim
- **Tests:** `tests/test_h2_05_traceability.py::test_claim_check_compares_compose`, `tests/test_h2_05_traceability.py::test_repo_adrs_carry_claims_that_match_compose`

#### Scenario: Default capabilities setting is live
- **WHEN** `MACY_DEFAULT_CAPABILITIES` is set and a workspace has no stored capabilities
- **THEN** the registry uses the setting, and the check fails if no engine code reads it
- **Tests:** `tests/test_h2_05_traceability.py::test_default_capabilities_follow_the_stack_setting`, `tests/test_h2_05_traceability.py::test_claim_check_needs_the_engine_to_read_the_default`

#### Scenario: Check runs on every PR
- **WHEN** `scripts/check.sh` or the CI `check` job runs
- **THEN** it calls `scripts/check_traceability.py`
- **Tests:** `tests/test_h2_05_traceability.py::test_check_runs_in_check_sh_and_ci`
