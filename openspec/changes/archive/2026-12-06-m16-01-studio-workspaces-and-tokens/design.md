# Design — `M16-01` Studio Workspaces and Tokens

> **Reference:** [M16 Plan](../../../../docs/plans/M16.md#m16-01) · [ADR-037](../../../../docs/adr/ADR-037-team-rbac-and-magic-invites.md) · [ADR-038](../../../../docs/adr/ADR-038-remote-mcp-oauth21-and-user-tokens.md)

```mermaid
flowchart LR
    Me["GET /api/v1/auth/me\nroles normalized"] --> Pick["Workspace switcher\n(sidebar select)"]
    Pick --> Load["Home, Drafts, Ideas\nfor the chosen workspace"]
    Pick --> Role{"role"}
    Role -- "admin / editor" --> Nav["Matching navigation"]
    Role -- "anything else" --> Viewer["Viewer navigation"]
    Drawer["Connect AI drawer"] --> List["GET /api/v1/mcp/tokens"]
    List --> Revoke["DELETE /api/v1/mcp/tokens/{id}\n(next MCP call: 401)"]
```

- The API normalizes roles so the SPA never has to know legacy names such as `owner`.
- The token routes exist since `M15-01`; only the drawer UI is new. Revoked tokens are hidden from the list.
- The services keep all authorization (`H1-02`, `ADR-042`). The SPA only hides controls.
