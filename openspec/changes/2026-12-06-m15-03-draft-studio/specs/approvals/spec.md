# approvals Delta Specification

## ADDED Requirements

### Requirement: Human draft edits return to the quality check
`edit_draft` SHALL let an `admin` or `editor` change `title`, `meta_description`, or `body_md` on the latest revision of a draft in status `draft`, `pass`, `revision`, or `reject`. It SHALL set the status to `draft` and emit `draft.edited`, so Gate 2 needs a new passing quality report (`F15`, `ADR-037`).

#### Scenario: Edit sends a passed draft back to the check
- **WHEN** an `editor` edits the body of a `pass` draft
- **THEN** the payload changes, the status is `draft`, `draft.edited` names the changed fields, and `decide_draft` refuses the draft until it passes again
- **Tests:** `tests/test_m15_03_draft_studio_api.py::test_edit_returns_draft_to_quality_check`

#### Scenario: Final or older drafts refuse edits
- **WHEN** the draft is `approved`, `published`, `declined`, or `evaluating`, or is not the latest revision, or a field is empty
- **THEN** `edit_draft` refuses and the draft does not change
- **Tests:** `tests/test_m15_03_draft_studio_api.py::test_edit_refuses_final_older_or_empty`
