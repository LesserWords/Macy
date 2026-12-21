# mcp-server Delta Specification

## ADDED Requirements

### Requirement: Proposals need the latest revision
`macy_propose_draft_edit` and accept SHALL refuse a draft that is not the latest revision of its brief, because the proposal could never be saved. An accept whose guarded save still refuses the save race SHALL return `409 DRAFT_CHANGED` with a hint to reload the draft, compare it with the proposal and accept again (#221).

#### Scenario: Proposal on an older revision
- **WHEN** a chat client proposes an edit to a draft that has a newer revision
- **THEN** it is refused and nothing is stored
- **Tests:** `tests/test_m18_06_ai_proposals.py::test_propose_on_an_older_revision_is_refused`

#### Scenario: Accept after a newer revision
- **WHEN** an editor accepts a pending proposal after a newer revision of the draft was created
- **THEN** the accept is refused as not the latest revision, even with `confirm_stale`, and the proposal stays pending
- **Tests:** `tests/test_m18_06_ai_proposals.py::test_accept_after_a_newer_revision_is_refused`

#### Scenario: Guarded save refuses an accept
- **WHEN** the guarded save of an accept matches no row (the draft changed under it)
- **THEN** the API returns `409 DRAFT_CHANGED` with the proposal hint, and the proposal stays pending
- **Tests:** `tests/test_m18_06_ai_proposals.py::test_accept_that_loses_the_save_race_gets_the_proposal_hint`
