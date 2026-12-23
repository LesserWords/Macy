## ADDED Requirements

### Requirement: Publish mode is draft or live
A publish request and a publisher default SHALL accept only `draft` or `live`. A stored `scheduled` default SHALL read as `draft`.

#### Scenario: Scheduled request
- **WHEN** a publish request asks for `scheduled`
- **THEN** the request is refused
- **Slice:** S4
- **Tests:** `tests/test_contracts.py::test_publish_request_rejects_scheduled_mode`

#### Scenario: Stored scheduled default
- **WHEN** a publisher app saved earlier holds `scheduled` as its default
- **THEN** a publish sends `draft`, never `live`
- **Slice:** S4
- **Tests:** `tests/test_publishing.py::test_stored_scheduled_default_mode_publishes_as_draft_331`
