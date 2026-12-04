# admin-ui Delta Specification

## ADDED Requirements

### Requirement: Capability-gated Team & Invites panel and Magic Invite redemption screen
The Admin UI SHALL render a bilingual (`pt-BR` and `en-US`) **Team & Invites** panel when `team-collab` is enabled (omitting it when disabled in Solo Pocket) and SHALL render an invite acceptance screen whenever `?invite=<token>` is present in query parameters (`ADR-029`, `ADR-037`, `F19`).

#### Scenario: Invited editor redeems Magic Invite link in browser and approves content
- **WHEN** an `admin` generates an invite link in **Team & Invites** and the invited `editor` opens `?invite=<token>` and submits their password
- **THEN** the `editor` joins the workspace, can approve Gate 1 and Gate 2 items, and remains blocked from saving Integrations
