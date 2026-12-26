# sources Delta Specification

## ADDED Requirements

### Requirement: An edit without topics keeps the stored topics
A source edit that does not send `topics` SHALL keep the stored topics. An empty list SHALL clear them.

#### Scenario: Topics not sent
- **WHEN** an admin edits a source and sends no `topics`
- **THEN** the stored topics do not change
- **Slice:** S1
- **Tests:** `tests/test_issues_276_278.py::test_source_edit_without_topics_keeps_them`

#### Scenario: Empty list sent
- **WHEN** an admin edits a source and sends `topics: []`
- **THEN** the source has no topics
- **Slice:** S1
- **Tests:** `tests/test_issues_276_278.py::test_source_edit_with_empty_topics_clears_them`

### Requirement: An edit without enabled keeps the source on or off
A source edit that does not send `enabled` SHALL keep the stored value. A new source without `enabled` SHALL be on.

#### Scenario: Switched-off source edited
- **WHEN** an admin edits a switched-off source and sends no `enabled`
- **THEN** the source stays switched off
- **Slice:** S2
- **Tests:** `tests/test_issues_276_278.py::test_source_edit_without_enabled_keeps_it_disabled`

#### Scenario: Value sent or source new
- **WHEN** an admin creates a source without `enabled`, or sends `enabled` in an edit
- **THEN** the new source is on, and the sent value is stored
- **Slice:** S2
- **Tests:** `tests/test_issues_276_278.py::test_source_create_without_enabled_is_enabled_and_edit_can_set_it`

#### Scenario: Feed address edited while switched off
- **WHEN** an admin edits a switched-off source and changes its `feed_url`
- **THEN** the address is saved and no feed is fetched
- **Slice:** S2
- **Tests:** `tests/test_issues_276_278.py::test_edit_of_a_switched_off_source_does_not_fetch_its_new_feed`
