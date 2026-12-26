# admin-ui Delta Specification

## ADDED Requirements

### Requirement: Home shows the monthly spend of the workspace
Studio Home SHALL read the monthly spend from the field that `GET /api/v1/home` returns.

#### Scenario: Spend shown
- **WHEN** the workspace has spend this month
- **THEN** Home shows that amount
- **Slice:** S1
- **Tests:** `tests/test_issues_276_278.py::test_home_type_reads_only_fields_home_returns` (Studio half: `web/src/__tests__/HomeSpend.test.tsx`; journey: `tests/e2e/test_marketing_studio_e2e.py::test_j_studio_team_editor_and_solo_pocket`)

#### Scenario: No unknown status field
- **WHEN** Studio declares the Home status type
- **THEN** each declared field is in the `GET /api/v1/home` response
- **Slice:** S1
- **Tests:** `tests/test_issues_276_278.py::test_home_type_reads_only_fields_home_returns`
