# operations Delta Specification

## ADDED Requirements

### Requirement: An MCP process reads the instance key and never creates it
In Pocket mode, `macy mcp` SHALL load the stored instance key before it serves a tool. It SHALL NOT create or write the key file. When it has no key, it SHALL stop with a message that names the key file and says to start Studio first. Stateless and demo MCP SHALL start without a key (`F22`, `ADR-030`, `ADR-039`).

#### Scenario: Stored key file
- **WHEN** the MCP entry starts in Pocket mode with a stored key file
- **THEN** it can decrypt a stored value, and the file does not change
- **Slice:** S3
- **Tests:** `tests/test_pocket_bootstrap.py::test_mcp_entry_decrypts_with_stored_key`

#### Scenario: Missing key file
- **WHEN** there is no key file and no key in the environment
- **THEN** it stops before it serves, names the file, and writes nothing
- **Slice:** S3
- **Tests:** `tests/test_pocket_bootstrap.py::test_mcp_entry_missing_key_file_stops`

#### Scenario: No database
- **WHEN** the MCP entry starts with `--stateless` or `--mock` and no key
- **THEN** it starts and writes no file
- **Slice:** S3
- **Tests:** `tests/test_pocket_bootstrap.py::test_mcp_without_a_database_needs_no_key`

#### Scenario: Team and Pocket stacks
- **WHEN** the stack starts its `mcp` service
- **THEN** the service mounts the data volume of Studio and waits until Studio is healthy
- **Slice:** S3
- **Tests:** `tests/test_pocket_bootstrap.py::test_mcp_service_mounts_the_volume_with_the_key`
