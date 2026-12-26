## ADDED Requirements

### Requirement: Webhook audit events record the replaced row
A webhook save or delete SHALL read the `before` of its audit event from the row locked in the write transaction (`F06`).

#### Scenario: A save overlaps a second save
- **WHEN** two saves of one subscription overlap
- **THEN** each event's `before` is the row that its write replaced
- **Slice:** S3
- **Tests:** `tests/test_issue_287_locked_before.py::test_webhook_save_records_the_row_it_replaced`, `tests/test_issue_287_locked_before.py::test_an_event_is_delivered_while_a_webhook_save_holds_its_row`

#### Scenario: A save overlaps a delete
- **WHEN** a save and a delete of one subscription overlap
- **THEN** the delete event's `before` is the row that was removed
- **Slice:** S3
- **Tests:** `tests/test_issue_287_locked_before.py::test_webhook_delete_records_the_row_it_removed`
