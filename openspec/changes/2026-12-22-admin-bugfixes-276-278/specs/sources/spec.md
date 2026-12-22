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
