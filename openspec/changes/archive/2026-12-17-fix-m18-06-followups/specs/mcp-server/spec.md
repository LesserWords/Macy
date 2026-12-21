# mcp-server Delta Specification

## ADDED Requirements

### Requirement: Proposals use one stale rule and need an editable draft
Accepting a proposal SHALL apply the stale rule of the proposal list: a `base_revision` or `base_body_sha256` that differs from the saved draft needs `confirm_stale: true`. `macy_propose_draft_edit` SHALL refuse a draft whose status is not editable (`approved`, `evaluating`, `published`, `declined`), because its proposals could never be accepted (#207).

#### Scenario: Proposal stale only by revision
- **WHEN** an editor accepts a proposal whose body hash matches but whose `base_revision` differs, without `confirm_stale`
- **THEN** the accept fails with a conflict and the proposal stays pending; with `confirm_stale: true` it is saved
- **Slice:** S4
- **Tests:** `tests/test_m18_06_ai_proposals.py::test_accept_of_a_proposal_stale_by_revision_needs_confirm`

#### Scenario: Proposal on a locked draft
- **WHEN** a chat client proposes an edit to an `approved`, `evaluating`, `published` or `declined` draft
- **THEN** it is refused and nothing is stored
- **Slice:** S4
- **Tests:** `tests/test_m18_06_ai_proposals.py::test_propose_on_a_locked_draft_is_refused`
