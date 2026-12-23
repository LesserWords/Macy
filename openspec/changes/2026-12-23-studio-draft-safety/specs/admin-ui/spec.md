## ADDED Requirements

### Requirement: Unsaved draft changes are kept or discarded on purpose
Studio SHALL ask before a person leaves a draft with unsaved changes, and SHALL NOT let an action change the draft status or replace its text while there are unsaved changes.

#### Scenario: Leave with unsaved changes
- **WHEN** an editor changes the text and opens another screen or workspace
- **THEN** Studio asks first, and **Cancel** keeps the draft and the text
- **Tests:** `tests/e2e/test_marketing_studio_e2e.py::test_j_studio_draft_safety`, `web/src/__tests__/DraftSafety.test.tsx`

#### Scenario: Decision with unsaved changes
- **WHEN** a draft has unsaved changes
- **THEN** **Approve**, **Approve & next**, **Publish**, **Decline**, **Quick check**, **Full check**, proposal accept, image slot save and the Brief tab **Run** and **Write** cannot be activated, and Studio says to save or discard first
- **Tests:** `tests/e2e/test_marketing_studio_e2e.py::test_j_studio_draft_safety`, `web/src/__tests__/DraftSafety.test.tsx`

### Requirement: The draft list shows every idea's latest draft
`GET /api/v1/drafts` SHALL return the latest revision of each idea in every status, and SHALL NOT cut the list by default.

#### Scenario: Needs work and more than 30
- **WHEN** a workspace has a draft with status `revision` or `reject`, and more than 30 ideas with drafts
- **THEN** each of them is in Drafts and on Home with its status, and no superseded revision is listed
- **Tests:** `tests/test_studio_draft_list_api.py::test_draft_list_has_latest_revision_of_every_idea`

### Requirement: A post sent in draft mode is not called published
Studio SHALL show **Sent as draft** with the destination and date for a post that has no live publication.

#### Scenario: Draft mode
- **WHEN** an approved draft is sent to a destination in draft mode
- **THEN** the decision bar, the Drafts list, Home and the rows of Published posts show **Sent as draft**, and none of them calls that post **Published**, in `en-US` and `pt-BR`
- **Tests:** `tests/test_studio_draft_list_api.py::test_draft_list_names_the_publication_mode`, `tests/test_studio_draft_list_api.py::test_draft_detail_names_every_publication_mode`, `tests/test_studio_draft_list_api.py::test_publications_route_returns_mode`, `web/src/__tests__/DraftSafety.test.tsx`

### Requirement: A broken pasted answer is not offered as a change
Send to AI SHALL show an error for a pasted answer that is broken JSON, and SHALL offer no change.

#### Scenario: Broken paste
- **WHEN** a person pastes `{bad json` and selects **Show changes**
- **THEN** an error shows below the field with no preview, and a valid JSON or Markdown answer still works
- **Tests:** `tests/e2e/test_marketing_studio_e2e.py::test_j_studio_draft_safety`, `web/src/__tests__/SendToAI.test.tsx`
