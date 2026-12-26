# Design — `M16-02` Connected Apps

> **Reference:** [M16 Plan](../../../../docs/plans/M16.md#m16-02) · [F05](../../../../docs/features/F05-integrations-management.md)

```mermaid
flowchart LR
    UI["Connected Apps"] --> List["GET /api/v1/integrations"]
    List --> Strip["masked_secrets -> secret_set booleans"]
    UI -- "Apply preset" --> Preset["POST /api/v1/admin/integrations/preset"]
    UI -- "Save app" --> Save["PUT /api/v1/admin/integrations/{port}"]
    UI -- "Test" --> Test["POST /api/v1/admin/integrations/{port}/test"]
    Preset & Save & Test --> Svc["services (admin tier)"]
```

- The routes drop `masked_secrets` and return `secret_set: {field: true}`, so no secret text, mask, or length reaches the browser.
- The list route is read tier (`list_integrations`), so it sits outside `/api/v1/admin/*`; the admin guard test covers the three write routes.
- `test_integration` raises `ValueError` for a failed check; the route returns `{ok: false, message}` so Studio shows a badge.
