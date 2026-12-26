# Design — `H1-01` Invite Redemption Authenticates Existing Accounts

> **Reference:** [ADR-037](../../../../docs/adr/ADR-037-team-rbac-and-magic-invites.md) · [H1 Plan](../../../../docs/plans/H1.md#h1-01)

```mermaid
flowchart TD
    Start["accept_workspace_invite(token, email)"] --> Valid{"Invite pending\nand email matches?"}
    Valid -- "No" --> Deny["ValueError / PermissionError"]
    Valid -- "Yes" --> Exists{"User exists\nfor email?"}
    Exists -- "No" --> Create["Create user\nSet chosen password (optional)"]
    Exists -- "Yes" --> Proof{"authenticated_email == email\nor current password valid?"}
    Proof -- "No" --> Deny
    Proof -- "Yes" --> Keep["Keep existing credentials"]
    Create --> Role["Role = max(existing, invited)"]
    Keep --> Role
    Role --> Done["Membership + accepted_at + event\nauthenticated flag returned"]
```

- Reuse `authenticate_local_user` for the password proof so the existing per-email rate limit applies.
- Map `AuthError` to `PermissionError` so callers keep one failure type.
- Rank roles `viewer < editor < admin` (`owner` normalizes to `admin`).
