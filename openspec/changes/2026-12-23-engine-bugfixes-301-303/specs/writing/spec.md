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

#### Scenario: Invalid pack at import, adaptation or evaluation
- **WHEN** an invalid format pack is used to import, adapt, check or evaluate a draft
- **THEN** it is refused before any model call or new row, and a stored draft keeps its status
- **Slice:** S1
- **Tests:** `tests/test_review2_301_303.py::test_an_invalid_format_pack_is_refused_before_any_call_or_row`, `tests/test_review2_301_303.py::test_an_invalid_format_pack_leaves_the_draft_status`

#### Scenario: A revised brief
- **WHEN** a revision is routed to the brief
- **THEN** the new brief keeps the format and funnel stage
- **Slice:** S1
- **Tests:** `tests/test_review2_301_303.py::test_a_revised_brief_keeps_its_format_and_funnel_stage`

#### Scenario: A stored format that cannot be written
- **WHEN** a stored brief holds a format that no pack has
- **THEN** a request for a known format makes a new brief, and the write preview refuses the old one and names the repair
- **Slice:** S1
- **Tests:** `tests/test_review2_301_303.py::test_a_stored_format_with_other_case_is_made_again`, `tests/test_review2_301_303.py::test_the_write_preview_refuses_a_brief_with_an_unknown_format`, `tests/test_issue_329.py::test_cli_refusal_names_the_cli_repair`, `tests/test_issue_329.py::test_mcp_refusal_names_the_mcp_repair`, `tests/test_issue_329.py::test_api_refusal_names_the_studio_repair`
