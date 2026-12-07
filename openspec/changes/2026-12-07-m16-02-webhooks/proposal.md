# Proposal

**Plan Item:** `M16-02` — Webhooks in Studio
**Issue:** #28
**Features:** `F06`, `F19`
**ADRs:** `ADR-008`, `ADR-036`

## Why

The `M16` parity table lists Webhooks as a Streamlit screen with no Studio home. `M16-03` removes Streamlit.

## What Changes

- **API:** `GET /api/v1/webhooks` and `GET /api/v1/webhooks/deliveries` (read tier); `POST /api/v1/admin/webhooks` (`201`, signing secret returned once), `DELETE /api/v1/admin/webhooks/{id}`, and `POST /api/v1/admin/webhooks/{id}/deliveries/{event_id}/resend` (admin tier).
- **Webhooks** in Workspace Settings: add an address with the events to send, see the signing secret once, delete a webhook, and see a delivery log with plain statuses and **Resend**. `pt-BR` and `en-US`.

## Out of Scope

- Editing an existing webhook (delete and add again, as in Streamlit).

## Capabilities

### New Capabilities
- None.

### Modified Capabilities
- `admin-ui`: Studio Webhooks.
