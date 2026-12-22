# Proposal

**Plan Item:** none — bug fixes #276, #277, #278
**Features:** `F04`, `F05`, `F06`, `F08`, `F22`
**ADRs:** `ADR-017`, `ADR-029`, `ADR-043`, `ADR-046`

## Why

Studio Home shows zero monthly spend, because it reads a field that the API does not send. An edit of a source without `topics` clears the stored topics. Four admin writes leave no, or too little, audit trail.

## What Changes

- Studio Home reads `monthly_spend_usd`.
- `save_source` keeps the stored topics when a request does not send `topics`. A request with an empty list still clears them. The rule is in the service, because other clients can omit the field too.
- Webhook save and delete and sitemap import emit `settings.changed`.
- `workspace.capabilities_updated` also holds the list before and after the change.
- App link events also hold the previous parent of each port.
- A URL in an audit event holds only scheme, host and port. A path, query or user part can hold a token.

## Out of Scope

- Other source fields that a request can omit.
- A Studio screen for the audit log.

## Capabilities

### Modified Capabilities
- `admin-ui`: Home shows the monthly spend that the API sends.
- `sources`: an edit without `topics` keeps them.
- `webhooks`: subscription writes are audited.
- `publishing`: a sitemap import is audited.
- `capabilities`: a capability change records the value before.
- `integrations`: an app link change records the previous parent.
