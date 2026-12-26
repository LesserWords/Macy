# publishing Delta Specification

## ADDED Requirements

### Requirement: A draft request is never scheduled to go live
When a publish asks for a draft and the publisher answers `scheduled`, the system SHALL refuse the answer and record a failed publish. The reason SHALL say that the post is scheduled in the destination and how to repair it (`F16`).

#### Scenario: First publish as a draft
- **WHEN** a draft publish gets the answer `scheduled`
- **THEN** the publication is failed with the reason, the draft stays approved, and no `article.published` event is emitted
- **Slice:** S1
- **Tests:** `tests/test_publishing.py::test_scheduled_answer_to_a_draft_request_is_refused_366`

#### Scenario: Draft publish of a live article
- **WHEN** a member publishes a live article as a draft and the answer is `scheduled`
- **THEN** the call fails with the reason, and the stored live publication does not change
- **Slice:** S1
- **Tests:** `tests/test_publishing.py::test_scheduled_answer_to_a_draft_request_keeps_the_live_post_366`
