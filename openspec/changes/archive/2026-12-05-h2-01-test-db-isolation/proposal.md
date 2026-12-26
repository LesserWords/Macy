# Proposal

**Plan Item:** `H2-01` — Test Database Isolation & Green Local Suite
**Issue:** #43
**Features:** `F20`
**ADRs:** `ADR-018`

## Why

Eleven test files default to `localhost:5432/macy`, which is also the default developer database. A local test run without exported URLs wrote fixture rows and ran a retention purge against a developer database. One test (`test_context_overlay`) hardcodes that URL, so it fails on every machine that does not serve it, and `scripts/check.sh` stops before diff coverage, hotspots, hygiene, and OpenSpec checks.

## What Changes

- **One setting:** `TEST_DATABASE_URL` selects the test database. `tests/conftest.py` derives `DATABASE_URL`, `OWNER_DATABASE_URL`, `RETENTION_DATABASE_URL`, and `MIGRATION_DATABASE_URL` from it before collection. `TEST_OWNER_DATABASE_URL` and `TEST_RETENTION_DATABASE_URL` override the derived role URLs.
- **Test databases only:** The session stops when any resolved database name does not end in `_test`.
- **Unset is safe:** When `TEST_DATABASE_URL` is unset, every database URL points to an unreachable `*_test` address and `db_conn` fails with a setup message. Live E2E runs that need no database still work.
- **No hardcoded URLs:** Test files read the derived variables. CI and the developer guide create and migrate `macy_test`.

## Out of Scope

- Deployed-stack smoke tests (`H2-02`).
- Changes to production database configuration.

## Capabilities

### New Capabilities
- None.

### Modified Capabilities
- `tooling`: The test suite resolves every database URL from one test setting and refuses non-test databases.
