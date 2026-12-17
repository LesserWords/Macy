# tooling Delta Specification

## ADDED Requirements

### Requirement: Red evidence fails on assertions only
The system SHALL reject a `test(red):` commit whose tests fail on `NotImplementedError`, `ImportError`, `AttributeError`, `NameError`, an undefined table or column, or a missing route name, and SHALL name each such test and its exception type (`ADR-043`). A failed assertion or `pytest.raises` without a raise SHALL count as red evidence.

#### Scenario: Red test fails on a stub
- **WHEN** the tests of a `test(red):` commit fail on `NotImplementedError`, a missing module or a missing attribute
- **THEN** `red_evidence.py` exits non-zero and names the test and the exception type
- **Tests:** `tests/test_h2_06_templates.py::test_red_commit_failing_on_a_stub_or_missing_object_fails`

#### Scenario: Red test fails on an assertion
- **WHEN** the tests of a `test(red):` commit fail on `assert` or on `pytest.raises` "DID NOT RAISE"
- **THEN** `red_evidence.py` accepts the commit
- **Tests:** `tests/test_h2_06_templates.py::test_red_commit_failing_on_an_assertion_passes`
