# tooling Delta Specification

## ADDED Requirements

### Requirement: A stale web build stops the gate
`scripts/check.sh` SHALL stop before its first check when `web/dist` is missing or older than the web sources or the lockfile, and SHALL name the build command. The CI job `test` SHALL apply the same rule before pytest.

#### Scenario: Old or missing build
- **WHEN** a web source or the lockfile is newer than the build, a source was deleted after it, or there is no build
- **THEN** the gate exits with status 2, names the build command and runs no check
- **Slice:** S1
- **Tests:** `tests/test_check_sh.py::test_stale_web_build_stops_the_gate_before_any_check`, `tests/test_check_sh.py::test_ci_checks_the_web_build_before_the_tests`

### Requirement: Short way back after a failed test
`scripts/check.sh --after-tests <test>...` SHALL run every step of the gate, with pytest limited to the named tests and their coverage added to the coverage of the full run before it. It SHALL refuse a call that names no test. It SHALL stop while a test that failed has not passed since.

#### Scenario: Only named tests failed
- **WHEN** a full run failed only in named tests and the person passes them to `--after-tests`
- **THEN** pytest runs only those tests, and every other step runs as in the full gate
- **Slice:** S1
- **Tests:** `tests/test_check_sh.py::test_after_tests_reruns_only_the_named_tests_and_every_other_step`

#### Scenario: A failed test is not named
- **WHEN** pytest still lists a test that failed and did not pass since
- **THEN** the gate exits with status 1 and names that test
- **Slice:** S1
- **Tests:** `tests/test_check_sh.py::test_after_tests_stops_while_a_failed_test_has_not_passed`

#### Scenario: Wrong arguments
- **WHEN** the call names no test or has an unknown argument
- **THEN** the gate exits with status 2 and runs no check
- **Slice:** S1
- **Tests:** `tests/test_check_sh.py::test_gate_refuses_wrong_arguments`

### Requirement: The full test run is parallel with one database per worker
The full gate and the CI job `test` SHALL run the whole pytest suite in parallel. Each worker SHALL use its own copy of the migrated test database, and the name of the copy SHALL end in `_test`.

#### Scenario: Parallel run
- **WHEN** the full gate or the CI job `test` runs pytest
- **THEN** the suite runs on several workers and no worker reads the rows of another
- **Slice:** S1
- **Tests:** `tests/test_check_sh.py::test_full_gate_runs_the_whole_suite_in_parallel`, `tests/test_h2_01_test_db_isolation.py::test_each_parallel_worker_has_its_own_database`
