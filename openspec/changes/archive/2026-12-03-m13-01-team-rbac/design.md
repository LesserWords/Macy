# Design — `M13-01` Workspace RBAC & Opt-In `team-collab` Capability

> **Reference:** [ADR-029](../../../../docs/adr/ADR-029-capability-plugins-and-switchboard.md) · [ADR-037](../../../../docs/adr/ADR-037-team-rbac-and-magic-invites.md) · [M13 Plan](../../../../docs/plans/M13.md)

## Architecture & Zero-Bloat Modularity

```mermaid
flowchart TD
    Call["Service Call (user_id, workspace_id)"] --> Mem["require_member() -> raw role"]
    Mem --> Norm["normalize_workspace_role()\n('owner' -> 'admin')"]
    Norm --> Check{"Operation Class"}
    Check -- "Read-Only" --> AllowAll["Allow admin | editor | viewer"]
    Check -- "Editorial / Audit Write" --> AllowWrite["require_role('admin', 'editor')\nReject viewer"]
    Check -- "Gate 1 / Gate 2 / Publish" --> TeamCap{"team-collab Enabled?"}
    TeamCap -- "No (Solo Pocket Default)" --> CreatorOnly["Require admin + campaign.created_by\n(Preserves ADR-013)"]
    TeamCap -- "Yes (Team Workspace)" --> Delegable["Allow any workspace admin | editor\nRecord decided_by + event"]
    Check -- "Admin Settings / Secrets / Caps" --> AdminOnly["require_role('admin')\nReject editor & viewer"]
```

## Non-Blocking Migration Strategy (`squawk`-Safe)

PostgreSQL dropping an old `CHECK` constraint and adding a wider `CHECK (...) NOT VALID` followed by `VALIDATE CONSTRAINT` avoids long `ACCESS EXCLUSIVE` table scans while keeping `db/schema.sql` authoritative:

1. `ALTER TABLE memberships DROP CONSTRAINT IF EXISTS memberships_role_check;`
2. `ALTER TABLE memberships ADD CONSTRAINT memberships_role_check CHECK (role IN ('owner', 'admin', 'editor', 'viewer')) NOT VALID;`
3. `ALTER TABLE memberships VALIDATE CONSTRAINT memberships_role_check;`
