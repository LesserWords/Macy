# Design — `M16-01` Campaign and Brand Settings

> **Reference:** [M16 Plan](../../../../docs/plans/M16.md#m16-01) · [ADR-014](../../../../docs/adr/ADR-014-admin-ui-and-services.md)

```mermaid
flowchart LR
    Days["Weekdays + time"] --> Cron["scheduleToCron\n0 9 * * 1"]
    Preset["Strategy preset"] --> Weights["scoring_weights (sum 100)"]
    Cron & Weights --> Put["PUT /api/v1/admin/campaign"]
    Put --> Svc["services.save_campaign\n(cron + weights validated)"]
    Chips["Banned-word chips"] --> Brand["PUT /api/v1/admin/brand"]
    Yaml["Advanced: YAML"] --> Import["POST /api/v1/admin/brand/yaml"]
```

- `web/src/lib/schedule.ts` turns weekdays and a time into a cron line and back. A cron line it cannot read shows as "Custom schedule" and is kept on save.
- The presets live in the SPA; the service still rejects any weight set that does not sum to `100`.
- Reads stay outside `/api/v1/admin/*` because they are read-tier services; the admin guard test covers every write.
