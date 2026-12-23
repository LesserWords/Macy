## ADDED Requirements

### Requirement: An unknown or invalid format pack is an error
A brief or draft SHALL NOT use a built-in format when the named format pack is unknown or fails validation (`F12`).

#### Scenario: Unknown format name
- **WHEN** a brief is requested with a `format_slug` that no format pack has
- **THEN** the request is refused with the known formats, and no brief is stored
- **Slice:** S1
- **Tests:** `tests/test_issue_301_format_slug.py::test_mcp_brief_with_an_unknown_format_is_refused`, `tests/test_issue_301_format_slug.py::test_writing_from_a_brief_with_an_unknown_format_is_refused`

#### Scenario: Format pack fails validation
- **WHEN** a brief is requested for a format pack that fails validation
- **THEN** the request is refused with the validation problem, and no brief is stored
- **Slice:** S1
- **Tests:** `tests/test_issue_301_format_slug.py::test_an_invalid_format_pack_stops_the_brief`

#### Scenario: Wrong value or slug in a format pack
- **WHEN** a format pack has a wrong value, a wrong rubric item, or a slug that differs from its directory
- **THEN** the pack is invalid and the error names the problem
- **Slice:** S1
- **Tests:** `tests/test_review_pack_version_and_format.py::test_an_invalid_format_pack_is_a_pack_error`
