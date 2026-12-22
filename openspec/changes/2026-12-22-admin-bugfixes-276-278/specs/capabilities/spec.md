# capabilities Delta Specification

## ADDED Requirements

### Requirement: A capability change records the value before
The `workspace.capabilities_updated` event SHALL hold the enabled capabilities before and after the change.

#### Scenario: Value before recorded
- **WHEN** an admin switches a capability off
- **THEN** the event holds the list before and the list after
- **Slice:** S1
- **Tests:** `tests/test_issues_276_278.py::test_capability_change_records_the_value_before`

#### Scenario: Stored capability no longer installed
- **WHEN** the stored list holds a slug that is not installed and an admin saves capabilities
- **THEN** the save succeeds and the event holds the stored list as the value before
- **Slice:** S1
- **Tests:** `tests/test_issues_276_278.py::test_capability_change_repairs_an_unknown_stored_slug`
