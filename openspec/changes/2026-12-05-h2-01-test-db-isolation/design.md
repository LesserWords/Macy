# Design — `H2-01` Test Database Isolation

```mermaid
flowchart TD
    Env{"TEST_DATABASE_URL set?"}
    Env -- "No" --> Sentinel["All URLs -> unreachable unset_test host\n(db_conn fails with setup message)"]
    Env -- "Yes" --> Name{"Every database name ends in _test?"}
    Name -- "No" --> Stop["pytest UsageError\n(session stops)"]
    Name -- "Yes" --> Export["Export DATABASE_URL, OWNER_, RETENTION_, MIGRATION_DATABASE_URL"]
    Export --> Tests["Fixtures, E2E helpers, and services read the exported URLs"]
```

| Setting | Source |
|---|---|
| `DATABASE_URL` (app role) | `TEST_DATABASE_URL` |
| `OWNER_DATABASE_URL`, `MIGRATION_DATABASE_URL` | `TEST_OWNER_DATABASE_URL`, else `TEST_DATABASE_URL` with the dev `owner` credentials |
| `RETENTION_DATABASE_URL` | `TEST_RETENTION_DATABASE_URL`, else `TEST_DATABASE_URL` with the dev `retention` credentials |

- `tests/dbenv.py::resolve_test_db_env` is a pure function, so the guard is unit-tested without a database.
- `pytest_configure` in `tests/conftest.py` applies it before any test module reads the environment.
- Temporary databases that E2E helpers create from the owner URL (`macy_modes_*`, `macy_onb_*`, `macy_jpock_*`) stay on the test server.
