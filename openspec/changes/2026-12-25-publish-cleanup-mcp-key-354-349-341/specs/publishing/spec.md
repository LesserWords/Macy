# publishing Delta Specification

## ADDED Requirements

### Requirement: An answer that is not live is stored as a draft
When a publisher answers `draft` or `scheduled`, the system SHALL store the publication with `status = published` and `mode = draft`, for any requested mode, with the send time as its date. The publication SHALL NOT read as live. `article.published` SHALL keep the answered status (`F16`).

#### Scenario: The destination keeps a draft or schedules the post
- **WHEN** a live publish gets the answer `draft` or `scheduled`
- **THEN** the address and external id are stored in draft mode, and the draft is published
- **Slice:** S1
- **Tests:** `tests/test_publishing.py::test_answer_that_is_not_live_is_stored_as_draft_354`

#### Scenario: The post goes live later
- **WHEN** a member publishes it again as live and the answer is `published`
- **THEN** the same row becomes live, and `publication.mode_changed` records draft to live
- **Slice:** S1
- **Tests:** `tests/test_publishing.py::test_answer_that_is_not_live_is_stored_as_draft_354`
