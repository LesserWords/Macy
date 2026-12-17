# Design — `M16-02` Webhooks

> **Reference:** [M16 Plan](../../../../docs/plans/M16.md#m16-02) · [F06](../../../../docs/features/F06-webhooks.md)

```mermaid
flowchart LR
    UI["Webhooks"] --> List["GET /api/v1/webhooks\nGET /api/v1/webhooks/deliveries"]
    UI -- "Add webhook" --> Create["POST /api/v1/admin/webhooks\n(secret shown once)"]
    UI -- "Delete" --> Del["DELETE /api/v1/admin/webhooks/{id}"]
    UI -- "Resend" --> Resend["POST .../deliveries/{event_id}/resend\n(sends now)"]
    Create & Del & Resend --> Svc["services (admin tier, SSRF checks)"]
```

- `services.save_subscription` validates the address (`safe_http`) and returns the secret only on creation; list routes never return it.
- Resend sends at once (`execute_immediately=True`), as Streamlit does.
