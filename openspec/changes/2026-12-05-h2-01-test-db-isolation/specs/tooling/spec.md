# tooling Delta Specification

## ADDED Requirements

### Requirement: Test suite uses only an explicit test database
The test suite SHALL resolve every database URL from the single `TEST_DATABASE_URL` setting (with optional per-role overrides), SHALL refuse to run when a resolved database name does not end in `_test`, and SHALL NOT contain a hardcoded developer database address (`ADR-018`, `F20`).

#### Scenario: Non-test database is refused
- **WHEN** `TEST_DATABASE_URL` or a role override names a database that does not end in `_test`
- **THEN** the pytest session stops before collection with a message naming the database
- **Tests:** `tests/test_h2_01_test_db_isolation.py::test_resolver_refuses_databases_not_named_test`, `tests/test_h2_01_test_db_isolation.py::test_session_stops_before_collection_on_a_non_test_database`

#### Scenario: Unset setting never reaches a real database
- **WHEN** `TEST_DATABASE_URL` is unset
- **THEN** every database URL points to an unreachable test address and database fixtures fail with a setup message
- **Tests:** `tests/test_h2_01_test_db_isolation.py::test_unset_setting_points_every_url_at_an_unreachable_test_address`

#### Scenario: No hardcoded developer database
- **WHEN** a test file contains the default developer database address
- **THEN** the isolation test fails
- **Tests:** `tests/test_h2_01_test_db_isolation.py::test_no_test_file_hardcodes_the_developer_database`
