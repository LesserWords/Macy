# integrations Delta Specification

## ADDED Requirements

### Requirement: A webhook delete is safe under concurrency
A webhook delete SHALL succeed while the same workspace emits an event or deletes another webhook. No delivery SHALL stay for a deleted webhook.

#### Scenario: An event overlaps a delete
- **WHEN** an event is emitted during a delete
- **THEN** both succeed and no delivery stays
- **Slice:** S1
- **Tests:** `tests/test_webhooks.py::test_delete_survives_concurrent_event`, `tests/test_webhooks.py::test_delete_waits_for_an_uncommitted_event`

#### Scenario: Two deletes overlap
- **WHEN** two webhooks are deleted at once
- **THEN** both succeed
- **Slice:** S1
- **Tests:** `tests/test_webhooks.py::test_two_concurrent_deletes_succeed`
