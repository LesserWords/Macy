# Design — `M16-01` Sources Settings

> **Reference:** [M16 Plan](../../../../docs/plans/M16.md#m16-01) · [F04](../../../../docs/features/F04-source-management.md)

```mermaid
flowchart LR
    List["GET /api/v1/sources"] --> UI["Sources settings"]
    UI -- "switch" --> Toggle["PUT /api/v1/admin/sources/{id}/enabled"]
    UI -- "add / edit" --> Save["POST /api/v1/admin/sources\n(source_id for edit)"]
    Toggle & Save --> Svc["services (admin + editorial-pipeline)"]
```

- One `POST` covers add and edit, as `services.save_source` does.
- The form takes the domain from the address with the native `URL` parser; the service still validates it.
- The section shows only while `editorial-pipeline` is on; the services refuse the writes otherwise (`ADR-042`).
