## ADDED Requirements

### Requirement: A re-pointed app link tells the previous parent
When a port's link moves to a new parent, each different previous parent SHALL get a "cleared" event in the same transaction. That event SHALL NOT name the new parent (`ADR-046`).

#### Scenario: A port moves from parent A to parent B
- **WHEN** an admin re-points a port from parent A to parent B
- **THEN** A's audit log holds one "cleared" event for that child and port, without B's id
- **Slice:** S4
- **Tests:** `tests/test_issue_288_repoint_event.py::test_repoint_tells_the_previous_parent`, `tests/test_issue_288_repoint_event.py::test_each_previous_parent_hears_only_about_its_port`

#### Scenario: Two re-points of one child at the same moment
- **WHEN** two re-points of one port overlap
- **THEN** each replaced parent gets one "cleared" event
- **Slice:** S4
- **Tests:** `tests/test_issue_288_repoint_event.py::test_two_repoints_at_once_tell_each_replaced_parent`
