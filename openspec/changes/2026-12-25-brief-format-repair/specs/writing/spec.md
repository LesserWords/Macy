# writing Delta Specification

## ADDED Requirements

### Requirement: The refusal of an unknown stored format names the repair of the surface
The CLI, MCP and the API SHALL each name their own repair when they refuse a stored brief whose format no format pack has (`F12`).

#### Scenario: CLI
- **WHEN** `macy write` or `macy evaluate` meets such a brief
- **THEN** the error names `macy brief --force --format-slug`
- **Slice:** S1
- **Tests:** `tests/test_issue_329.py::test_cli_refusal_names_the_cli_repair`

#### Scenario: MCP
- **WHEN** an MCP tool meets such a brief
- **THEN** the error names `macy_get_editorial_brief` with `force_regenerate` and `format_slug`
- **Slice:** S1
- **Tests:** `tests/test_issue_329.py::test_mcp_refusal_names_the_mcp_repair`

#### Scenario: API
- **WHEN** an API request meets such a brief
- **THEN** the response has the code `BRIEF_FORMAT_UNKNOWN` and names the **Brief** tab
- **Slice:** S1
- **Tests:** `tests/test_issue_329.py::test_api_refusal_names_the_studio_repair`

#### Scenario: An old draft of a brief with an unknown format
- **WHEN** a draft is evaluated whose brief has an unknown format
- **THEN** the refusal says to make a new brief and write a new draft, and that this draft keeps its old brief
- **Slice:** S1
- **Tests:** `tests/test_issue_329.py::test_cli_refusal_names_the_cli_repair`, `tests/test_issue_329.py::test_mcp_refusal_names_the_mcp_repair`, `tests/test_issue_329.py::test_api_refusal_names_the_studio_repair`, `web/src/__tests__/DraftStudio.test.tsx::says the %s repair in the person's language only (#329)`

#### Scenario: The idea already has a brief with a known format
- **WHEN** the old draft is evaluated after the brief was repaired
- **THEN** the refusal says only to write a new draft from the new brief
- **Slice:** S1
- **Tests:** `tests/test_issue_329.py::test_old_draft_of_a_repaired_brief_asks_only_for_a_new_draft`
