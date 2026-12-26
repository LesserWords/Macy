# runs Delta Specification

## ADDED Requirements

### Requirement: A blocked ad-hoc run says why
When a weekly run stops the re-run of an ad-hoc run, the refusal SHALL say so. A refusal for an unknown stored format SHALL name how to make a new brief.

#### Scenario: Blocked ad-hoc run
- **WHEN** a client re-runs it while the campaign has a weekly run
- **THEN** the refusal names the reason
- **Slice:** S4
- **Tests:** `tests/test_issue_330.py::test_blocked_adhoc_rerun_says_why`

#### Scenario: Unknown stored format
- **WHEN** evaluation or a brief action reads it
- **THEN** the refusal names the repair
- **Slice:** S4
- **Tests:** `tests/test_issue_330.py::test_unknown_format_is_refused`, `tests/test_issue_329.py::test_cli_refusal_names_the_cli_repair`, `tests/test_issue_329.py::test_mcp_refusal_names_the_mcp_repair`, `tests/test_issue_329.py::test_api_refusal_names_the_studio_repair`
