# Design — `H1-02` Central RBAC Action Policy

> **Reference:** [ADR-037](../../../../docs/adr/ADR-037-team-rbac-and-magic-invites.md) · [H1 Plan](../../../../docs/plans/H1.md#h1-02)

```mermaid
flowchart LR
    Call["Public service\n(workspace_id, user_id)"] --> Auth["_authorize(action)"]
    Auth --> Table[("ACTION_ROLES\naction -> roles")]
    Table -- "role allowed" --> Work["Validation, I/O, spend"]
    Table -- "role missing" --> Deny["PermissionError\n(no work done)"]
```

| Tier | Roles | Examples |
|---|---|---|
| `read` | `admin`, `editor`, `viewer` | `list_drafts`, `get_draft`, `cost_summary`, own MCP tokens |
| `write` | `admin`, `editor` | research, scoring, briefs, drafts, imports, audits, Gate 1/2, publish |
| `admin` | `admin` | integrations, webhooks, campaigns, brand, sources, capabilities, members, invites |

- Read services keep `require_member`, which equals the `read` tier. The contract test proves every service matches its tier.
- Gate services keep `_validate_topic_approver` after the tier check, so `ADR-013` creator locking still applies when `team-collab` is off.
- `run_url_audit` and `run_site_crawl` accept no `workspace_id` for CLI and stateless MCP runs. These runs persist nothing and skip the check. A workspace-scoped call without an acting member is denied.
