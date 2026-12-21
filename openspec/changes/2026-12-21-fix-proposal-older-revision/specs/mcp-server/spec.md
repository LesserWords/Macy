# mcp-server Delta Specification

## ADDED Requirements

### Requirement: Proposals need the latest revision
`macy_propose_draft_edit` SHALL refuse a draft that is not the latest revision of its brief, because its proposal could never be accepted. An accept that loses the save race SHALL return `409 DRAFT_CHANGED` with a hint to reload the draft, compare it with the proposal and accept again (#221).

#### Scenario: Proposal on an older revision
- **WHEN** a chat client proposes an edit to a draft that has a newer revision
- **THEN** it is refused and nothing is stored
- **Tests:** `tests/test_m18_06_ai_proposals.py::test_propose_on_an_older_revision_is_refused`

#### Scenario: Accept loses the save race
- **WHEN** a save lands between the stale check and the write of an accept
- **THEN** the API returns `409 DRAFT_CHANGED` with the proposal hint, and the proposal stays pending
- **Tests:** `tests/test_m18_06_ai_proposals.py::test_accept_that_loses_the_save_race_gets_the_proposal_hint`
