# writing Delta Specification

## ADDED Requirements

### Requirement: Front matter of an imported draft holds plain values
The system SHALL accept a draft of at most 200,000 characters, with its front matter. It SHALL accept at most 100,000 characters and 10 levels of YAML front matter, without YAML anchors, aliases, tags or a key that occurs twice. `title`, `slug` and `meta_description` SHALL be plain values of at most 300, 300 and 500 characters. `source_urls` SHALL have at most 200 entries and a number fewer than 1,000 characters. All imports (API, CLI, MCP, `.md` and `.pdf`) SHALL use the same rules.

#### Scenario: Front matter breaks a rule
- **WHEN** an imported draft has an anchor, an alias, a tag, the same key twice, a syntax error, or a list as its title
- **THEN** the import stops with one short validation error before any write, and the API answers `400 INVALID_REQUEST`
- **Slice:** S1
- **Tests:** `tests/test_draft_front_matter.py::test_front_matter_that_is_not_plain_is_refused`, `tests/test_draft_front_matter.py::test_import_route_answers_400`, `tests/test_draft_front_matter.py::test_cli_import_and_stateless_check_refuse_it`, `tests/test_draft_front_matter.py::test_mcp_import_refuses_it`, `tests/test_draft_front_matter.py::test_refused_before_a_value_is_built`

#### Scenario: Syntax error
- **WHEN** the front matter is not valid YAML
- **THEN** the error names the line, and only this error has the hint about quotes
- **Slice:** S1
- **Tests:** `tests/test_draft_front_matter.py::test_syntax_error_names_the_line`, `tests/test_draft_front_matter.py::test_hint_about_quotes_is_for_syntax_errors_only`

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

#### Scenario: Role and text in the API
- **WHEN** a draft is too long or has a character that Macy cannot save (NUL or half of a character pair)
- **THEN** the API answers 403 to a viewer and 400 to an editor, the answer does not hold the text, and nothing is written
- **Slice:** S1
- **Tests:** `tests/test_draft_front_matter.py::test_import_route_checks_the_role_and_then_the_text`, `tests/test_draft_front_matter.py::test_import_route_answers_400`

#### Scenario: PDF file
- **WHEN** a `.pdf` file is imported or adapted
- **THEN** it is refused before the layout step if its plain text is too long, and the layout step runs once
- **Slice:** S1
- **Tests:** `tests/test_draft_front_matter.py::test_long_pdf_is_refused_before_the_layout_step`, `tests/test_draft_front_matter.py::test_adapted_pdf_is_read_once`

#### Scenario: Language check of a long word
- **WHEN** a draft has a very long word in any script, or a start in the right language and a longer part in another language
- **THEN** the detector reads the whole text, with a space after each 60 characters of a long word and with accents joined to their letters, and the check finds the wrong language
- **Slice:** S1
- **Tests:** `tests/test_research.py::test_language_of_one_very_long_word_is_found_in_time`, `tests/test_quality_checks.py::test_language_check_reads_the_whole_draft`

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

#### Scenario: Kind of a claim
- **WHEN** a claim has a kind that is not `fact`, `analysis` or `recommendation`
- **THEN** the import stops before any write, and the error names the field and the kinds; an empty kind is `analysis`, and spaces and capital letters do not matter
- **Slice:** S1
- **Tests:** `tests/test_draft_front_matter.py::test_claim_kind_error_names_the_field_and_the_kinds`, `tests/test_draft_front_matter.py::test_claim_kind_that_the_database_holds_is_kept`, `tests/test_draft_front_matter.py::test_import_route_answers_400`

#### Scenario: Claims that Macy does not keep
- **WHEN** the answer to a Send to AI action has a claim with another kind or without a source
- **THEN** the proposal is accepted with one ledger row, and the model gets the same answer schema as for a draft
- **Slice:** S1
- **Tests:** `tests/test_m18_06_ai_actions_integrated.py::test_claims_that_are_not_kept_do_not_fail_a_paid_answer`, `tests/test_m18_06_ai_actions_integrated.py::test_the_model_gets_the_same_answer_schema_as_before`

#### Scenario: Long source address
- **WHEN** a source address of an import, an adaptation or `macy_ingest_research_documents` has more than 2,500 bytes in its normal form
- **THEN** the call stops before any write or model call, and the error gives the position of the address and not its value
- **Slice:** S1
- **Tests:** `tests/test_draft_front_matter.py::test_long_source_address_is_refused_before_a_write`, `tests/test_mcp_research_gate1.py::test_ingest_names_the_position_of_an_address_that_is_too_long`

#### Scenario: Another format
- **WHEN** a draft starts with `{` and a quoted name, or its first line is only `{` or `+++`
- **THEN** the import stops with an error that tells the user to write `name: value` lines between two `---` lines
- **Slice:** S1
- **Tests:** `tests/test_draft_front_matter.py::test_metadata_without_a_complete_block_is_refused`

#### Scenario: Block that is not complete
- **WHEN** the first line of a draft starts with `---` and no complete block follows: no closing rule, an indented closing rule, `...` as the end, a comment after the first rule, or only one horizontal rule
- **THEN** the import stops, and the error tells the user to add the closing `---` line or to remove the first line
- **Slice:** S1
- **Tests:** `tests/test_draft_front_matter.py::test_metadata_without_a_complete_block_is_refused`

#### Scenario: Empty line in the front matter
- **WHEN** the text between the first two `---` lines has an empty line and then text that is not indented
- **THEN** the import stops with an error, so that body text is not lost when the closing rule is missing; an export with empty lines in its values is imported
- **Slice:** S1
- **Tests:** `tests/test_draft_front_matter.py::test_metadata_without_a_complete_block_is_refused`, `tests/test_draft_front_matter.py::test_export_with_empty_lines_in_its_values_is_imported_again`

#### Scenario: Many accents
- **WHEN** a draft, or a passage of a claim check, has a very long run of separate accents
- **THEN** the check ends in a few seconds
- **Slice:** S1
- **Tests:** `tests/test_draft_front_matter.py::test_stateless_check_of_many_accents_ends_in_time`, `tests/test_draft_front_matter.py::test_claim_check_of_many_accents_ends_in_time`

#### Scenario: Characters before the front matter
- **WHEN** white space, byte-order marks, zero-width or control characters come before the first `---` line, or the line ends are CR only
- **THEN** the front matter is read and does not reach the body
- **Slice:** S1
- **Tests:** `tests/test_draft_front_matter.py::test_hidden_start_and_old_line_ends_do_not_hide_the_metadata`

#### Scenario: Text between rules
- **WHEN** a draft starts with text between two `---` lines and this text is not a YAML map
- **THEN** the import stops with an error that says how to correct it, so that notes are not published; an empty block is left out
- **Slice:** S1
- **Tests:** `tests/test_draft_front_matter.py::test_text_between_rules_that_is_not_a_map_is_refused`, `tests/test_draft_front_matter.py::test_empty_front_matter_is_left_out`

#### Scenario: Windows line ends
- **WHEN** a draft has CRLF line ends, with or without front matter
- **THEN** the body has LF line ends
- **Slice:** S1
- **Tests:** `tests/test_draft_front_matter.py::test_windows_line_ends_become_plain_line_ends`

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
