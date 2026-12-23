## ADDED Requirements

### Requirement: Unsaved draft changes are kept or discarded on purpose
Studio SHALL ask before a person leaves a draft with unsaved changes, and SHALL NOT let an action change the draft status or replace its text while there are unsaved changes.

#### Scenario: Leave with unsaved changes
- **WHEN** an editor changes the text and opens another screen or workspace
- **THEN** Studio asks first, and **Cancel** keeps the draft and the text
- **Tests:** `tests/e2e/test_marketing_studio_e2e.py::test_j_studio_draft_safety`, `web/src/__tests__/DraftSafety.test.tsx`

#### Scenario: Decision with unsaved changes
- **WHEN** a draft has unsaved changes
- **THEN** **Approve**, **Approve & next**, **Publish**, **Decline**, **Quick check**, **Full check**, proposal accept, **Accept changes** in Send to AI, image slot save and the Brief tab **Run** and **Write** cannot be activated, and Studio says to save or discard first
- **Tests:** `tests/e2e/test_marketing_studio_e2e.py::test_j_studio_draft_safety`, `web/src/__tests__/DraftSafety.test.tsx`

#### Scenario: Request still running
- **WHEN** a request on the draft runs
- **THEN** the text is read-only and every action that changes the status or replaces the text waits, with the working line as its reason
- **Tests:** `tests/e2e/test_marketing_studio_e2e.py::test_j_studio_draft_safety`, `web/src/__tests__/DraftSafety.test.tsx`

#### Scenario: Late answer
- **WHEN** an open, a check, an import or **Approve & next** ends after the person moved on or typed
- **THEN** the screen, the text and the tab stay; only the newest open applies
- **Tests:** `tests/e2e/test_marketing_studio_e2e.py::test_j_studio_draft_safety`, `web/src/__tests__/DraftSafety.test.tsx`

#### Scenario: Draft that cannot be edited
- **WHEN** a draft is approved, published or declined
- **THEN** **Edit text** is disabled and says why
- **Tests:** `tests/e2e/test_marketing_studio_e2e.py::test_j_studio_draft_safety`, `web/src/__tests__/DraftSafety.test.tsx`

#### Scenario: Bar below the header
- **WHEN** a draft scrolls at 375 or 1280 px
- **THEN** the decision bar stays fully below the page header
- **Tests:** `tests/e2e/test_marketing_studio_e2e.py::test_j_studio_draft_safety`

### Requirement: The draft list shows every idea's latest draft
`GET /api/v1/drafts` SHALL return the latest revision of each idea in every status, and SHALL NOT cut the list by default.

#### Scenario: Needs work and more than 30
- **WHEN** a workspace has a draft with status `revision` or `reject`, and more than 30 ideas with drafts
- **THEN** each of them is in Drafts and on Home with its status, and no superseded revision is listed
- **Tests:** `tests/test_studio_draft_list_api.py::test_draft_list_has_latest_revision_of_every_idea`

#### Scenario: Brief version first
- **WHEN** a newer brief version has a lower revision than an older one
- **THEN** the draft of the newer brief version is listed
- **Tests:** `tests/test_studio_draft_list_api.py::test_draft_list_prefers_the_newer_brief_version_over_a_higher_revision`

#### Scenario: Home count
- **WHEN** Home shows the number of drafts to review
- **THEN** it equals the number of latest drafts with status `pass` in the list
- **Tests:** `tests/test_studio_draft_list_api.py::test_home_gate2_count_matches_the_pass_drafts_in_the_list`

#### Scenario: Long list
- **WHEN** there are more than 50 drafts
- **THEN** drafts that need action come first, 50 show, and **Show more** shows the rest
- **Tests:** `tests/e2e/test_marketing_studio_e2e.py::test_j_studio_draft_safety`, `web/src/__tests__/DraftSafety.test.tsx`

### Requirement: A post sent in draft mode is not called published
Studio SHALL show **Sent as draft** for a post that has no live publication; the draft detail also shows the destination and date. A failed later publish SHALL NOT change what an earlier successful publish says.

#### Scenario: Draft mode
- **WHEN** an approved draft is sent to a destination in draft mode
- **THEN** the decision bar, the Drafts list, Home and the rows of Published posts show **Sent as draft**, and none of them calls that post **Published**, in `en-US` and `pt-BR`
- **Tests:** `tests/test_studio_draft_list_api.py::test_draft_list_names_the_publication_mode`, `tests/test_studio_draft_list_api.py::test_draft_detail_names_every_publication_mode`, `tests/test_studio_draft_list_api.py::test_publications_route_returns_mode`, `web/src/__tests__/DraftSafety.test.tsx`

#### Scenario: Live wins
- **WHEN** a draft has a live publication and a draft-mode one
- **THEN** it reads as published
- **Tests:** `tests/test_studio_draft_list_api.py::test_draft_list_names_live_when_a_later_draft_mode_publication_exists`

#### Scenario: Failed retry
- **WHEN** a publish fails after an earlier one succeeded
- **THEN** the post keeps its mode and state
- **Tests:** `tests/test_studio_draft_list_api.py::test_a_failed_retry_keeps_the_publication_that_succeeded`

### Requirement: A broken pasted answer is not offered as a change
Send to AI SHALL show an error for a pasted answer that is broken JSON, and SHALL offer no change.

#### Scenario: Broken paste
- **WHEN** a person pastes `{bad json`, or JSON of another shape, and selects **Show changes**
- **THEN** an error shows below the field with no preview, and a valid JSON or Markdown answer still works
- **Tests:** `tests/e2e/test_marketing_studio_e2e.py::test_j_studio_draft_safety`, `web/src/__tests__/SendToAI.test.tsx`
