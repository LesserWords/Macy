# writing Delta Specification

## ADDED Requirements

### Requirement: Front matter of an imported draft holds plain values
The system SHALL accept a draft of at most 200,000 characters, with its front matter. It SHALL accept at most 100,000 characters and 10 levels of YAML front matter, without YAML anchors, aliases or tags. `title`, `slug` and `meta_description` SHALL be plain values of at most 300, 300 and 500 characters. `source_urls` SHALL have at most 200 entries and a number fewer than 1,000 characters. All imports (API, CLI, MCP, `.md` and `.pdf`) SHALL use the same rules.

#### Scenario: Front matter breaks a rule
- **WHEN** an imported draft has an anchor, an alias, a tag, a syntax error, or a list as its title
- **THEN** the import stops with one short validation error before any write, and the API answers `400 INVALID_REQUEST`
- **Slice:** S1
- **Tests:** `tests/test_draft_front_matter.py::test_front_matter_that_is_not_plain_is_refused`, `tests/test_draft_front_matter.py::test_import_route_answers_400`, `tests/test_draft_front_matter.py::test_cli_import_and_stateless_check_refuse_it`, `tests/test_draft_front_matter.py::test_mcp_import_refuses_it`, `tests/test_draft_front_matter.py::test_refused_before_a_value_is_built`

#### Scenario: Syntax error
- **WHEN** the front matter is not valid YAML
- **THEN** the error names the line
- **Slice:** S1
- **Tests:** `tests/test_draft_front_matter.py::test_syntax_error_names_the_line`

#### Scenario: Plain values
- **WHEN** the title is text, a number or a date
- **THEN** the draft has this title; an empty title uses the first heading
- **Slice:** S1
- **Tests:** `tests/test_draft_front_matter.py::test_plain_title_is_kept`

#### Scenario: Levels
- **WHEN** the front matter has 10 levels of lists and maps
- **THEN** it is accepted
- **Slice:** S1
- **Tests:** `tests/test_draft_front_matter.py::test_nine_levels_are_accepted`

#### Scenario: Values at the limits
- **WHEN** the front matter, the slug and the description have their largest size
- **THEN** they are accepted
- **Slice:** S1
- **Tests:** `tests/test_draft_front_matter.py::test_values_at_the_limits_are_kept`

#### Scenario: Long draft
- **WHEN** the text of an import or an adaptation, also from a `.md` or `.pdf` file, has more than 200,000 characters
- **THEN** it is refused before it is parsed with the message "The draft is longer than 200000 characters.", and nothing is written, on each surface
- **Slice:** S1
- **Tests:** `tests/test_draft_front_matter.py::test_long_draft_is_refused_by_the_services`, `tests/test_draft_front_matter.py::test_long_draft_is_refused_by_mcp`, `tests/test_draft_front_matter.py::test_long_draft_is_refused_by_the_cli`, `tests/test_draft_front_matter.py::test_longest_draft_is_accepted`

#### Scenario: Long text that is not a number
- **WHEN** a quoted value has 1,000 or more digits
- **THEN** it is accepted as text
- **Slice:** S1
- **Tests:** `tests/test_draft_front_matter.py::test_long_text_that_is_not_a_number_is_kept`

#### Scenario: Long heading
- **WHEN** a draft without a title has a first heading of more than 300 characters
- **THEN** the title is cut at 300 characters and the draft can be exported and imported again
- **Slice:** S1
- **Tests:** `tests/test_draft_front_matter.py::test_long_heading_gives_a_title_that_can_be_imported_again`

#### Scenario: Source addresses
- **WHEN** `source_urls` has more than 200 entries
- **THEN** the import stops with a validation error; in a shorter map, entries that are not text are left out
- **Slice:** S1
- **Tests:** `tests/test_draft_front_matter.py::test_source_urls_are_text_and_limited`

#### Scenario: Another format
- **WHEN** a draft starts with a JSON block
- **THEN** the block stays in the body
- **Slice:** S1
- **Tests:** `tests/test_draft_front_matter.py::test_only_yaml_front_matter_is_read`

#### Scenario: Rules in the body
- **WHEN** a draft without front matter has `---` lines in its body
- **THEN** the body does not change
- **Slice:** S1
- **Tests:** `tests/test_draft_front_matter.py::test_rules_in_the_body_are_not_front_matter`

#### Scenario: File saved with a byte-order mark
- **WHEN** a file starts with a byte-order mark
- **THEN** its front matter is read
- **Slice:** S1
- **Tests:** `tests/test_draft_front_matter.py::test_byte_order_mark_before_the_front_matter`

#### Scenario: Exported draft
- **WHEN** a draft that `adapt-draft` wrote is imported again
- **THEN** title, slug, description, FAQ, CTA, claims and source addresses are the same
- **Slice:** S1
- **Tests:** `tests/test_draft_front_matter.py::test_exported_draft_is_imported_again_with_a_byte_order_mark`
