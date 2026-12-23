# Proposal

**Plan Item:** none — bug fix #327
**Features:** `F22`
**ADRs:** `ADR-030`, `ADR-039`

## Why

In the Team stack, the instance key is in the data volume. Only the API app loads it. The `worker` service cannot read a stored app credential or a webhook signing secret.

## What Changes

- The worker process loads the stored instance key before its loop starts.
- The worker process never creates a key. A missing key stops it with a message that names the file.
- Error reports no longer include local variables (hardening).
- The `mcp` service is not covered (`#341`).

## Capabilities

### Modified Capabilities
- `operations`: the worker process reads the instance key. Error reports include no local variables.
