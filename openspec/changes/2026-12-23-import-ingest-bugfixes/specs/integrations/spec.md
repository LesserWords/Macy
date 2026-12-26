# integrations Delta Specification

## ADDED Requirements

### Requirement: Key rotation reports skipped secrets
`rotate-key` SHALL rotate every secret that a current key can decrypt. It SHALL name each other integration secret by workspace and port only, print their number, and exit with a non-zero code when it skipped any.

#### Scenario: One row has an unknown key
- **WHEN** one row cannot be decrypted with any current key
- **THEN** the command names that row, reports one skipped, exits non-zero, and rotates the other rows
- **Slice:** S4
- **Tests:** `tests/test_issues_295_299.py::test_rotate_key_names_skipped_rows`
