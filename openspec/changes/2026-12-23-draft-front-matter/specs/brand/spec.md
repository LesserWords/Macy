# brand Delta Specification

## ADDED Requirements

### Requirement: Imported brand YAML holds plain values
The import of a brand profile as YAML text SHALL check the role first. It SHALL accept at most 100,000 characters and 10 levels, without YAML anchors, aliases, tags, a key that occurs twice or numbers of 1,000 or more characters. An error SHALL name the rule or the field and SHALL NOT hold a value.

#### Scenario: Text breaks a rule
- **WHEN** the text has an alias, a tag, too many levels or too many characters
- **THEN** the import stops before a value is built, and the API answers 400 without the text
- **Slice:** S1
- **Tests:** `tests/test_brand_yaml_rules.py::test_refused_before_a_value_is_built`, `tests/test_brand_yaml_rules.py::test_long_text_is_refused`

#### Scenario: Role
- **WHEN** a viewer, an editor or a user who is not a member of the workspace sends the text, also a text that is too long
- **THEN** the API answers 403 and the text is not read
- **Slice:** S1
- **Tests:** `tests/test_brand_yaml_rules.py::test_role_is_checked_first`, `tests/test_brand_yaml_rules.py::test_long_text_is_refused`

#### Scenario: Error text
- **WHEN** the text is not valid YAML, has the same key twice or a character that Macy cannot save, or a field is missing or not valid (also a `schema_version` that the database cannot hold)
- **THEN** the API answers 400, and the error names the line, the rule or the field, and no value
- **Slice:** S1
- **Tests:** `tests/test_brand_yaml_rules.py::test_error_names_the_rule_and_not_the_value`

#### Scenario: Exported profile
- **WHEN** an exported brand profile is imported again
- **THEN** it is saved as a new version
- **Slice:** S1
- **Tests:** `tests/test_m16_01_campaign_brand_api.py::test_brand_voice_chips_and_yaml_roundtrip`
