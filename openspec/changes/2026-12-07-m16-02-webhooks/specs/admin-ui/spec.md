# admin-ui Delta Specification

## ADDED Requirements

### Requirement: Studio Webhooks
Studio SHALL let an admin add a webhook with chosen events (signing secret shown once), delete it, and resend a delivery, and SHALL show every member the webhooks and the delivery log without the signing secret (`F06`).

#### Scenario: Admin adds, resends, and deletes a webhook
- **WHEN** an admin adds a webhook for `topic.decided`, an event fires, and the admin resends its delivery and then deletes the webhook
- **THEN** the secret shows only in the create response, the delivery log lists the event, the resend is delivered, and the list is empty after the delete
- **Tests:** `tests/test_m16_02_webhooks_api.py::test_webhooks_create_list_resend_and_delete`, `tests/test_m16_01_admin_api.py::test_admin_routes_refuse_editor_and_viewer`, `web/src/__tests__/Webhooks.test.tsx`
