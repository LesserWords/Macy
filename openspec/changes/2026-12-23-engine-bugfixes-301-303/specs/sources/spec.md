## ADDED Requirements

### Requirement: A source switch keeps a concurrent edit
A source switch SHALL change only the on or off state of the row that it replaces (`F04`).

#### Scenario: An edit is saved during a switch
- **WHEN** an admin saves an edit while another admin switches the same source off
- **THEN** the source keeps the edit and is off, and the `before` of each event is the row that the write replaced
- **Slice:** S4
- **Tests:** `tests/test_issue_317_source_switch.py::test_a_source_switch_during_an_edit_keeps_the_edit`
