# Proposal

**Plan Item:** none — hardening
**Features:** `F05`
**ADRs:** `ADR-005`, `ADR-008`, `ADR-028`, `ADR-043`

## Why

`ADR-008` keeps every plugin credential in the encrypted `secrets` column. The type of a plugin field decides where Macy stores it, so each credential field must be a `SecretStr`.

## What Changes

- The Search Console plugin and the rank tracker type their credentials as `SecretStr`.
- A credential that arrives in `settings` is stored in `secrets`.
- `macy encrypt-credentials` moves stored values to `secrets`. `--check` lists the apps to change.
- `services` hides a credential that is still in `settings`, and keeps it when an admin saves the app.
- An error about plugin settings names the fields only. An error about an address or a request header does not repeat it.
- An address with a user name or a password is not saved. A stored one is shown without them, and the command reports it.
- `null` in `secrets` clears a credential.
- An app is not saved when its plugin has an untyped credential field.

## Out of Scope

- Rotation of credentials and changes to old events. The runbook has the steps for the owner.

## Capabilities

### Modified Capabilities
- `integrations`: plugin credentials are typed, stored and moved as secrets.
