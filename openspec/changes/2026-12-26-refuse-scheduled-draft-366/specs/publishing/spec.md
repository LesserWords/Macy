# publishing Delta Specification

## ADDED Requirements

### Requirement: A draft request is never scheduled to go live
When a publish asks for a draft and the publisher answers `scheduled`, the system SHALL refuse the answer and record a failed publish. The reason SHALL name the post, say that it is scheduled in the destination, and say how to repair it. Studio and the CLI SHALL show the reason to the person who published (`F16`).

#### Scenario: First publish as a draft
- **WHEN** a draft publish gets the answer `scheduled`
- **THEN** the publication is failed with the reason, the draft stays approved, and no `article.published` event is emitted
- **Slice:** S1
- **Tests:** `tests/test_publishing.py::test_scheduled_answer_to_a_draft_request_is_refused_366`

#### Scenario: Draft publish of a live article
- **WHEN** a member publishes a live article as a draft and the answer is `scheduled`
- **THEN** the call fails with the reason, and the stored live publication keeps its status, mode, address and dates
- **Slice:** S1
- **Tests:** `tests/test_publishing.py::test_scheduled_answer_to_a_draft_request_keeps_the_live_post_366`

#### Scenario: Approve publishes at once
- **WHEN** a member approves a draft in Studio and the publish of that approval fails
- **THEN** Studio shows the reason and stays on this draft, also after **Approve & next**
- **Slice:** S1
- **Tests:** `web/src/__tests__/StudioFailures.test.tsx::shows why the publish of %s failed (#366)`

#### Scenario: Publish from the command line
- **WHEN** `macy publish` gets a failed publish
- **THEN** it prints the reason on the error output and ends with exit code 1
- **Slice:** S1
- **Tests:** `tests/test_publishing.py::test_cli_publish_failure_gives_the_reason_and_exit_code_1_366`

#### Scenario: A publisher plugin schedules a draft
- **WHEN** the publisher contract suite gets the answer `scheduled` to a draft request
- **THEN** the suite fails
- **Slice:** S1
- **Tests:** `tests/test_contract_suites.py::test_non_idempotent_fake_publisher_fails_contract`
