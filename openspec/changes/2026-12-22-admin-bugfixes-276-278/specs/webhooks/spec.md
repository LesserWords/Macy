# webhooks Delta Specification

## ADDED Requirements

### Requirement: Webhook subscription writes are audited
A save or delete of a webhook subscription SHALL emit `settings.changed` with the values before and after. The event SHALL NOT hold the signing secret, or the path, query or user part of the URL.

#### Scenario: Create, edit and delete
- **WHEN** an admin creates, edits and deletes a webhook
- **THEN** each write emits one event with before and after values
- **Slice:** S1
- **Tests:** `tests/test_issues_276_278.py::test_webhook_writes_are_audited_with_before_and_after`

#### Scenario: No secret in the event
- **WHEN** the webhook URL holds a token and the webhook has a signing secret
- **THEN** no event holds the token or the secret
- **Slice:** S1
- **Tests:** `tests/test_issues_276_278.py::test_webhook_audit_holds_no_secret`

#### Scenario: Change hidden by masking
- **WHEN** an edit changes only the path, query or user part of the URL
- **THEN** the event says `url_changed`
- **Slice:** S1
- **Tests:** `tests/test_issues_276_278.py::test_webhook_audit_flags_a_change_that_masking_hides`
