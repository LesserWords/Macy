# tooling Delta Specification

## MODIFIED Requirements

### Requirement: Scenarios in started changes name existing tests
`scripts/check_traceability.py` SHALL fail when a `#### Scenario` in an OpenSpec change with one or more ticked tasks has no `- **Tests:**` line, or names a test that does not exist. A test is `tests/<file>.py::<test>` or `web/src/<file>.test.tsx::<test title>` (`ADR-020`).

#### Scenario: Scenario without a Tests line
- **WHEN** a started change has a scenario with no `Tests:` line or a missing test ID
- **THEN** the check reports the spec file and scenario title and fails
- **Tests:** `tests/test_h2_05_traceability.py::test_scenario_check_finds_missing_tests`, `tests/test_h2_05_traceability.py::test_repo_scenarios_name_existing_tests`

#### Scenario: Web test
- **WHEN** a scenario names only a web test
- **THEN** the check passes for an existing file and title, and fails for a file alone or a wrong title
- **Slice:** S4
- **Tests:** `tests/test_h2_05_traceability.py::test_scenario_check_accepts_a_web_test_by_file_and_title`
