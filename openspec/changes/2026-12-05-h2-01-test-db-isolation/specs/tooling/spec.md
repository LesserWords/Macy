# tooling Delta Specification

## ADDED Requirements

### Requirement: Test suite uses only an explicit test database
The test suite SHALL resolve every database URL from the single `TEST_DATABASE_URL` setting (with optional per-role overrides), SHALL refuse to run when a resolved database name does not end in `_test`, and SHALL NOT contain a hardcoded developer database address (`ADR-018`, `F20`).

#### Scenario: Non-test database is refused
- **WHEN** `TEST_DATABASE_URL` or a role override names a database that does not end in `_test`
- **THEN** the pytest session stops before collection with a message naming the database

#### Scenario: Unset setting never reaches a real database
- **WHEN** `TEST_DATABASE_URL` is unset
- **THEN** every database URL points to an unreachable test address and database fixtures fail with a setup message

#### Scenario: No hardcoded developer database
- **WHEN** a test file contains the default developer database address
- **THEN** the isolation test fails
