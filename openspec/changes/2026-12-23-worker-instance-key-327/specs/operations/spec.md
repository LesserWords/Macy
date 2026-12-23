## ADDED Requirements

### Requirement: A worker process reads the instance key and never creates it
In Pocket mode, a worker process SHALL load the stored instance key before its loop starts. It SHALL NOT create or write the key file. When it has no key, it SHALL stop with a message that names the key file and says to start Studio first (`F22`, `ADR-030`, `ADR-039`).

#### Scenario: Stored key file
- **WHEN** the worker entry starts with `POCKET_MODE=true` and a stored key file
- **THEN** it can decrypt a stored value
- **Slice:** S1
- **Tests:** `tests/test_pocket_bootstrap.py::test_worker_entry_decrypts_with_stored_key`

#### Scenario: Missing key file
- **WHEN** the worker entry starts with `POCKET_MODE=true`, no key file, and no key in the environment
- **THEN** it stops before the loop, names the file, and writes nothing
- **Slice:** S1
- **Tests:** `tests/test_pocket_bootstrap.py::test_worker_entry_missing_key_file_stops`

#### Scenario: Key set by the operator
- **WHEN** the environment holds the key and there is no key file
- **THEN** the worker starts and writes no file
- **Slice:** S1
- **Tests:** `tests/test_pocket_bootstrap.py::test_worker_entry_uses_an_env_key_without_a_file`

### Requirement: Error reports include no local variables
Error reports to Sentry SHALL NOT include the local variables of stack frames (`F20`).

#### Scenario: Sentry starts
- **WHEN** Macy initializes Sentry
- **THEN** local variables are off
- **Slice:** S2
- **Tests:** `tests/test_observability.py::test_init_sentry_sends_no_local_variables`
