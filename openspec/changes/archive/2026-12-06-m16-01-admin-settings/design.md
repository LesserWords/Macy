# Design — `M16-01` Admin Settings

> **Reference:** [M16 Plan](../../../../docs/plans/M16.md#m16-01) · [ADR-037](../../../../docs/adr/ADR-037-team-rbac-and-magic-invites.md) · [ADR-042](../../../../docs/adr/ADR-042-capability-enforcement-in-services.md)

```mermaid
flowchart LR
    UI["Workspace Settings"] --> Admin["/api/v1/admin/*"]
    Admin --> Svc["engine.services\nACTION_ROLES (admin) + ACTION_CAPABILITY"]
    Svc -- "editor / viewer" --> Deny["403 PERMISSION_DENIED"]
    Svc -- "team-collab off" --> Off["403 CAPABILITY_DISABLED"]
    Svc -- "ok" --> Reload["App reloads Home → nav updates"]
```

| Route | Service | Tier |
|---|---|---|
| `PUT /api/v1/admin/capabilities` | `set_enabled_capabilities` | admin |
| `GET /api/v1/admin/invites` | `list_workspace_invites` | admin |
| `POST /api/v1/admin/invites` | `create_workspace_invite` | admin + `team-collab` |
| `DELETE /api/v1/admin/invites/{id}` | `revoke_workspace_invite` | admin |
| `PUT /api/v1/admin/members/{id}/role` | `set_workspace_member_role` | admin + `team-collab` |
| `DELETE /api/v1/admin/members/{id}` | `remove_workspace_member` | admin |
| `GET /api/v1/members` | `list_workspace_members` | read |

- A contract test lists every `/api/v1/admin/*` route; a new route without a guard case fails it.
- The switchboard sends the full list; the service keeps `core-compliance` on and rejects unknown slugs (`400`).
- The invite link is shown once: `<origin>/?invite=<token>`.
