# publishing Delta Specification

## ADDED Requirements

### Requirement: An answer that is not live is stored as a draft
When a publisher answers `draft`, or answers `scheduled` to a live request, the system SHALL store the publication with `status = published` and `mode = draft`, with the send time as its date. The publication SHALL NOT read as live. The date of a `scheduled` answer SHALL be kept in `scheduled_at` until the post is live (`F16`).

#### Scenario: The destination keeps a draft or schedules the post
- **WHEN** a live publish gets the answer `draft` or `scheduled`
- **THEN** the address and external id are stored in draft mode, and the draft is published
- **Slice:** S1
- **Tests:** `tests/test_publishing.py::test_answer_that_is_not_live_is_stored_as_draft_354`

#### Scenario: The post goes live later
- **WHEN** a member publishes it again as live and the answer is `published`
- **THEN** the same row becomes live, its date is the answered one or the time of this publish, and `scheduled_at` is empty
- **Slice:** S1
- **Tests:** `tests/test_publishing.py::test_scheduled_post_goes_live_later_354`

#### Scenario: Publish from the CLI
- **WHEN** `macy publish` stores the post in draft mode
- **THEN** it prints that the draft was sent as a draft and is not live
- **Slice:** S1
- **Tests:** `tests/test_publishing.py::test_cli_publish_says_when_the_post_is_not_live_354`

### Requirement: Publish events keep the requested mode
`article.published` and `publication.mode_changed` SHALL hold the stored mode, `requested_mode` and the answered `status`. For a published article, `publication.mode_changed` SHALL be emitted when the stored mode changes, or when the stored mode is not the requested one (`F16`).

#### Scenario: First live publish is not live
- **WHEN** a first live publish gets the answer `draft` or `scheduled`
- **THEN** `article.published` holds `mode = draft`, `requested_mode = live` and the answered status
- **Slice:** S1
- **Tests:** `tests/test_publishing.py::test_answer_that_is_not_live_is_stored_as_draft_354`

#### Scenario: A later live publish is not live
- **WHEN** a member publishes a published article as live and the answer is `scheduled`
- **THEN** `publication.mode_changed` records the actor, both modes, `requested_mode = live` and `scheduled`, also when the stored mode stays draft
- **Slice:** S1
- **Tests:** `tests/test_publishing.py::test_live_publish_answered_scheduled_keeps_the_decision_354`
