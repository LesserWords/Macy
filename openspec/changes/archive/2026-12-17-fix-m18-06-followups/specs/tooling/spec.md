# tooling Delta Specification

## ADDED Requirements

### Requirement: Red evidence fails on assertions only
The system SHALL reject a `test(red):` commit whose tests fail on `NotImplementedError`, `ImportError`, `AttributeError`, `NameError`, an undefined table or column, or a missing route name, and SHALL name each such test and its exception type (`ADR-043`). A failed assertion or `pytest.raises` without a raise SHALL count as red evidence.

#### Scenario: Red test fails on a stub
- **WHEN** the tests of a `test(red):` commit fail on `NotImplementedError`, a missing module or a missing attribute
- **THEN** `red_evidence.py` exits non-zero and names the test and the exception type
- **Slice:** S1
- **Tests:** `tests/test_h2_06_templates.py::test_red_commit_failing_on_a_stub_or_missing_object_fails`

#### Scenario: Red test fails on an assertion
- **WHEN** the tests of a `test(red):` commit fail on `assert` or on `pytest.raises` "DID NOT RAISE"
- **THEN** `red_evidence.py` accepts the commit
- **Slice:** S1
- **Tests:** `tests/test_h2_06_templates.py::test_red_commit_failing_on_an_assertion_passes`

### Requirement: Traceability is checked per ticked slice
The system SHALL check a scenario that has a `- **Slice:** S<n>` line only when slice `S<n>` is ticked in the change's `tasks.md`, and SHALL name that slice in each failure. A scenario without a `Slice` line SHALL be checked once any box of its change is ticked. A `Slice` line that names no slice of `tasks.md` SHALL fail.

#### Scenario: Unbuilt slice names a missing test
- **WHEN** S1 is ticked, S2 is not, and only an S2 scenario names a missing test
- **THEN** `check_traceability.py` passes; when an S1 scenario names a missing test, it fails and names slice S1
- **Slice:** S2
- **Tests:** `tests/test_h2_05_traceability.py::test_scenario_check_skips_scenarios_of_unticked_slices`, `tests/test_h2_05_traceability.py::test_a_slice_listed_twice_counts_as_ticked_when_any_line_is`

#### Scenario: Unknown slice fails
- **WHEN** a scenario has a `- **Slice:** S9` line and `tasks.md` has no S9 box
- **THEN** `check_traceability.py` fails and names the unknown slice S9
- **Slice:** S2
- **Tests:** `tests/test_h2_05_traceability.py::test_scenario_with_an_unknown_slice_fails`
