# Proposal

**Plan Item:** none — hardening
**Features:** `F01`
**ADRs:** `ADR-030`, `ADR-036`, `ADR-041`

## Why

The API is open to the network. Its answers must hold only what the client needs, and a request must have a known largest size.

## What Changes

- A failed password sign-in has the same answer and the same password check cost for each reason.
- A password sign-in closes its database connection before the password check.
- A validation error names each field, the reason and the error type only. A refused app address, prohibited phrase or brand YAML is not repeated.
- A Google sign-in cookie that cannot be read ends in the normal sign-in error.
- A security token with characters outside ASCII gets the normal 403.
- A text with a NUL character, which PostgreSQL cannot store, gets a 400 when a route would store it or look it up, and a log entry.
- The API and both bundled Caddyfiles refuse a request body larger than 2 MiB. FastAPI does this (`max_body_size`), so its lowest version is now 0.168.1.

## Capabilities

### Modified Capabilities
- `access`: uniform sign-in failure, validation answers and a request size limit.
