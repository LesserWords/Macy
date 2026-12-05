# Proposal

**Plan Item:** `H2-04` — Abuse-Case Contract Harness
**Issue:** #43
**Features:** `F01`, `F21`, `F22`
**ADRs:** `ADR-037`, `ADR-042`

## Why

The `H1-02` contract test checks roles inside one workspace. Nothing checked that a member of workspace A is denied on workspace B, or that every service that writes a credential (password hash, token, invite, OAuth grant) needs proof of identity. A new credential-writing service could ship with no check and a green suite.

## What Changes

- `tests/contracts/harness.py` holds the shared helpers (`workspace_actions`, `call_as`) moved from the `H1-02` test, an AST scan for credential writers, and `CREDENTIAL_WRITERS` (each writer with its proof kind).
- `tests/contracts/test_abuse_cases.py` runs a tenant-isolation sweep and one identity-proof check per proof kind.
- The completeness test fails when the scan finds an unclassified writer or a stale entry.
- A skipped capability test links to `ADR-042` (`M16-01`).
- `docs/guides/developer-guide.md` explains how to add a service to the harness.

## Out of Scope

- Capability enforcement (`M16-01`).
- Consent and session hardening (`H1-05`, `H1-06`).

## Capabilities

### New Capabilities
- None.

### Modified Capabilities
- `access`: Tenant isolation and identity proof for credential writers have contract tests.
