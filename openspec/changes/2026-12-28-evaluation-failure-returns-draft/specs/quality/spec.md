# quality Delta Specification

## ADDED Requirements

### Requirement: A failed evaluation returns the draft
When an evaluation stops with an error before its final status is saved, the system SHALL move the draft from `evaluating` back to `draft`, so a person can edit it or evaluate it again. When the database refuses this move, the system SHALL keep the first error and log the draft (`F14`).

#### Scenario: The evaluation stops with an error
- **WHEN** the AI call or the review raises an error, or a person interrupts the evaluation
- **THEN** the draft status is `draft`, and a second evaluation of the draft passes
- **Slice:** S1
- **Tests:** `tests/test_evaluation_failure.py::test_draft_can_be_evaluated_again_after_a_failure`

#### Scenario: The error comes after the final status
- **WHEN** the final status is saved and a later step raises an error
- **THEN** the draft keeps its final status
- **Slice:** S1
- **Tests:** `tests/test_evaluation_failure.py::test_failure_after_the_final_status_keeps_the_result`

#### Scenario: The database connection is lost
- **WHEN** the AI call fails and the database connection is closed
- **THEN** the caller gets the error of the AI call, and the log names the draft that stays `evaluating`
- **Slice:** S1
- **Tests:** `tests/test_evaluation_failure.py::test_lost_database_connection_keeps_the_first_error_and_logs_the_draft`
