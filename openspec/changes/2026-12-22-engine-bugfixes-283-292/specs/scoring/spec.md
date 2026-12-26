## ADDED Requirements

### Requirement: Scoring keeps the name of a shared source
Scoring SHALL name the source of a research record whether the source is the workspace's own or a shared pack source (`F09`).

#### Scenario: The document came from a shared source
- **WHEN** scoring reads a record whose document came from a shared source
- **THEN** the record carries that source's name
- **Slice:** S5
- **Tests:** `tests/test_issue_292_shared_source_name.py::test_scoring_names_a_shared_source`
