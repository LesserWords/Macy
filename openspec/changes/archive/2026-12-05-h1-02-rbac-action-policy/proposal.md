# Proposal

**Plan Item:** `H1-02` — Central RBAC Action Policy & Deny-by-Default Contract Test
**Issue:** #38
**Features:** `F01`, `F10`, `F15`, `F21`, `F22`
**ADRs:** `ADR-037`

## Why

`M13-01` specified that a `viewer` fails closed on every mutating service. Role checks live in each service, and about fifteen write or spend services check only membership. A `viewer`, including through a personal MCP token, can import drafts, run paid research, and revise briefs. An `editor` can overwrite the admin-owned brand profile through `autoseed_from_url`. No test enumerates services, so new services can repeat the gap.

## What Changes

- **One policy table:** `engine.services.ACTION_ROLES` maps every public workspace service to its allowed roles (`read`, `write`, or `admin` tier).
- **One enforcement helper:** Write and admin services call `_authorize(conn, action, ...)` as their first workspace step, before any validation or I/O.
- **Contract tests:** A test enumerates every public service that takes `workspace_id` and an acting user, requires exactly one policy entry, and calls each denied action as `viewer` and `editor` to assert `PermissionError` before any other outcome.

## Out of Scope

- Capability enforcement inside services (`H1-03`, ADR-042).
- Gate 1/Gate 2 creator-lock rules (`ADR-013`, unchanged; they still run after the role check).

## Capabilities

### New Capabilities
- None.

### Modified Capabilities
- `access`: All workspace services authorize through one action→roles policy and deny unlisted roles before doing work.
