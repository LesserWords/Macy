# Proposal

**Plan Item:** `M5-01a` D1
**Features:** `F05`, `F06`
**ADRs:** `ADR-008`

## Why

An operator removes the earlier instance key after a rotation. Thus, the command must cover each stored value under that key, and tell the operator when the key is free.

## What Changes

- `macy rotate-key` re-encrypts webhook secrets together with integration secrets, in one transaction.
- It names a webhook secret that no current key opens by the webhook id, and exits with an error.
- A save during a rotation is kept. A rotation that fails changes nothing.
- An app whose saved secret no current key opens takes new secrets. The save must hold each secret field of the app.
- The command takes the keys only from the configured list. It has no option for a key, so no key goes into the shell history, the process list or an error of the command line.
- It needs two different keys, and says when values are stored and none needed an earlier key.
- It waits at most 10 seconds for a lock. An interrupt ends it with the code 130. It sends no error report, and error reports hide instance keys.
- In Pocket mode each `macy` command that uses the database, `macy mcp` included, reads the key list from `.macy_secrets.json`. It never creates a key: a missing file is an error. A command without the database needs no key.
- A key file that is damaged or holds no key gives an error that names the file and the restore step. Studio stops too and does not replace the file. For a command, a key in the environment makes the file unnecessary.
- An error of the command shows its type only.
- The runbook says when to remove the earlier key, also for Pocket mode.

This change delivers D1 of `2026-11-10-m5-01a-ops-deploy-hardening`. It replaces the key rotation requirements and tasks of that change. `rotate_workspace_integration_keys` does the work of the planned `services.rotate_encryption_keys`.

## Capabilities

### Modified Capabilities
- `integrations`: key rotation covers all values under the instance key.
