# integrations Delta Specification

## ADDED Requirements

### Requirement: An app link change records the previous parent
Each `settings.changed` event of an app link change in the child workspace SHALL hold the previous parent of each port, or none.

#### Scenario: Set and re-point
- **WHEN** an admin links a port and then links it to another parent
- **THEN** each event holds the previous and the new parent
- **Slice:** S1
- **Tests:** `tests/test_issues_276_278.py::test_app_link_set_records_the_previous_parent`

#### Scenario: Clear
- **WHEN** an admin clears a link
- **THEN** the event holds the parent that was removed
- **Slice:** S1
- **Tests:** `tests/test_issues_276_278.py::test_app_link_clear_records_the_previous_parent`
