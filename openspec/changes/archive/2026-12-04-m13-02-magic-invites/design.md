# Design — `M13-02` Magic Invite Links & Capability-Gated Team Management

> **Reference:** [ADR-029](../../../../docs/adr/ADR-029-capability-plugins-and-switchboard.md) · [ADR-037](../../../../docs/adr/ADR-037-team-rbac-and-magic-invites.md) · [M13 Plan](../../../../docs/plans/M13.md)

## End-to-End Invite Flow

```mermaid
sequenceDiagram
    participant Admin as Workspace Admin
    participant UI as Macy UI / CLI
    participant Svc as engine.services
    participant DB as PostgreSQL (workspace_invites)
    participant Editor as Invited Marketer

    Admin->>UI: Invite ana@example.com as editor
    UI->>Svc: create_workspace_invite()
    Svc->>DB: INSERT SHA-256(token), expires_at = +7d
    Svc-->>UI: Return one-time ?invite=macy_inv_... URL
    Editor->>UI: Open ?invite=macy_inv_...
    UI->>Svc: inspect_workspace_invite(token)
    Editor->>UI: Set password (or Google OIDC) + Accept
    UI->>Svc: accept_workspace_invite(token, email, password)
    Svc->>DB: SELECT FOR UPDATE -> create user + membership -> set accepted_at
    Svc-->>Editor: Redirect into Workspace as editor
```
