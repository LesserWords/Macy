# writing Delta Specification

## ADDED Requirements

### Requirement: An imported draft emits draft.created
A draft import SHALL emit `draft.created` in the transaction that stores the draft, with the same fields as a draft the writer produces.

#### Scenario: Import a draft
- **WHEN** a member imports a draft
- **THEN** one `draft.created` event names the member, the draft, its brief and its run
- **Slice:** S3
- **Tests:** `tests/test_issues_295_299.py::test_import_leaves_draft_created_event`
