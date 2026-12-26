## ADDED Requirements

### Requirement: A capability save changes only its own config key
A capability save SHALL write only `enabled_capabilities`, and SHALL record as `before` the list that the write replaced (`ADR-029`).

#### Scenario: A colour save overlaps a capability save
- **WHEN** a colour save and a capability save of one workspace overlap
- **THEN** both values stay
- **Slice:** S2
- **Tests:** `tests/test_issue_283_config_keys.py::test_capability_save_keeps_a_colour_saved_during_it`, `tests/test_issue_283_config_keys.py::test_config_key_write_for_an_unknown_workspace_is_refused`

#### Scenario: Two capability saves overlap
- **WHEN** two capability saves of one workspace overlap
- **THEN** each event's `before` is the list that its write replaced
- **Slice:** S3
- **Tests:** `tests/test_issue_287_locked_before.py::test_capability_save_records_the_list_it_replaced`
