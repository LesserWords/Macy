# capabilities Delta Specification

## ADDED Requirements

### Requirement: A capability change records the value before
The `workspace.capabilities_updated` event SHALL hold the enabled capabilities before and after the change.

#### Scenario: Value before recorded
- **WHEN** an admin switches a capability off
- **THEN** the event holds the list before and the list after
- **Slice:** S1
- **Tests:** `tests/test_issues_276_278.py::test_capability_change_records_the_value_before`
