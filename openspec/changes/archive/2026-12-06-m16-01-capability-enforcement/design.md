# Design — `M16-01` Capability Enforcement in Services

> **Reference:** [ADR-042](../../../../docs/adr/ADR-042-capability-enforcement-in-services.md) · [M16 Plan](../../../../docs/plans/M16.md#m16-01)

```mermaid
flowchart LR
    Call["Public service\n(workspace_id, user_id)"] --> Role["ACTION_ROLES\nrole check"]
    Role -- "role missing" --> Deny["PermissionError"]
    Role -- "allowed" --> Cap["ACTION_CAPABILITY\ncapability check"]
    Cap -- "capability off" --> Off["CapabilityDisabled\n(API 403, MCP CAPABILITY_DISABLED)"]
    Cap -- "on or core" --> Work["Validation, I/O, spend"]
```

| Capability | Services it owns |
|---|---|
| `seo-audit` | `run_url_audit`, `run_site_crawl` |
| `editorial-pipeline` | research, scoring, Gate 1, briefs, generated drafts, claim checks, runs, campaigns, sources, sitemap import |
| `team-collab` | `create_workspace_invite`, `set_workspace_member_role` |
| `remote-mcp` | `create_user_mcp_token` |

- Services that also serve core screens stay ungated: Draft Studio review and publish, reads for Home, and brand settings.
- Clean-up actions stay open when a capability is off, so an admin can always reduce access: list and revoke invites, remove members, list and revoke personal tokens.
- Workspace-less runs (CLI, stateless MCP audits) skip both checks, as in `H1-02`.
- The capability read uses the same connection as the role check.
