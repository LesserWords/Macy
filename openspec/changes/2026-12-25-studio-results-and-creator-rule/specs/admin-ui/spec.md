# admin-ui Delta Specification

## ADDED Requirements

### Requirement: A written brief and an idea decision keep their result
Studio SHALL NOT show a brief write or an idea decision as failed when only a later read fails, and SHALL say what did not load.

#### Scenario: The lists do not reload after a write
- **WHEN** a brief is written and the list reload fails
- **THEN** the cost preview closes and the page says that a part did not load
- **Slice:** S1
- **Tests:** `web/src/__tests__/StudioFailures.test.tsx::keeps the write when only the list reload fails`

#### Scenario: The written draft does not open
- **WHEN** a brief is written and the new draft cannot be read
- **THEN** the Brief tab says that the draft was written but did not open, and why
- **Slice:** S1
- **Tests:** `tests/e2e/test_marketing_studio_e2e.py::test_j_studio_decisions_without_team_collab`, `web/src/__tests__/StudioFailures.test.tsx::says that the new draft did not open, not that the write failed`

#### Scenario: Unsaved text keeps the written draft from opening
- **WHEN** a member types in an image slot while a brief is written
- **THEN** the text stays and Studio says that the draft was written and is in **Drafts**, in the Brief tab while it is open and on the page otherwise
- **Slice:** S1
- **Tests:** `web/src/__tests__/StudioFailures.test.tsx::says %s that unsaved text kept the new draft from opening`

#### Scenario: The lists do not reload after an idea decision
- **WHEN** an idea decision works and the list reload fails
- **THEN** the idea stays off the list and the page offers **Try again**
- **Slice:** S1
- **Tests:** `tests/e2e/test_marketing_studio_e2e.py::test_j_studio_decisions_without_team_collab`

### Requirement: The reason of a failed publish ends with a later publication
Draft Studio SHALL drop the reason of a failed publish once it reads a publication of the same destination that was made after the failure.

#### Scenario: Someone else publishes the draft
- **WHEN** a publish fails, another member publishes the draft and the first member opens it again
- **THEN** the reason is gone
- **Slice:** S1
- **Tests:** `web/src/__tests__/DraftStudioGate2.test.tsx::after a first publish by someone else`, `web/src/__tests__/DraftStudioGate2.test.tsx::after a re-publish by someone else`

#### Scenario: The draft was published before the failure
- **WHEN** a re-publish fails and nobody publishes after it
- **THEN** the reason stays
- **Slice:** S1
- **Tests:** `web/src/__tests__/DraftStudioGate2.test.tsx::but not because of the publication from before the failure`

### Requirement: Draft Studio decides by the campaign creator rule
Without `team-collab`, Draft Studio SHALL disable **Approve**, **Decline** and **Publish** for every member except the admin who created the campaign, and SHALL say why (`ADR-013`, `ADR-037`).

#### Scenario: A member who may edit but not decide
- **WHEN** an editor, or an admin who did not create the campaign, opens a draft without `team-collab`
- **THEN** the decisions are disabled with a visible reason in `en-US` or `pt-BR`, and **Edit text** works
- **Slice:** S2
- **Tests:** `tests/e2e/test_marketing_studio_e2e.py::test_j_studio_decisions_without_team_collab`, `web/src/__tests__/StudioRoles.test.tsx::disables the decisions for %s and says why, but not the edits`

#### Scenario: A member who may decide
- **WHEN** the campaign creator, or an editor with `team-collab`, opens a draft
- **THEN** the decisions are enabled
- **Slice:** S2
- **Tests:** `web/src/__tests__/StudioRoles.test.tsx::offers them to %s`

#### Scenario: The editorial pipeline is off
- **WHEN** an admin opens a draft in a workspace without `editorial-pipeline` and without `team-collab`
- **THEN** the same rule applies: only the admin who created the campaign gets the decisions
- **Slice:** S2
- **Tests:** `web/src/__tests__/StudioRoles.test.tsx::with the editorial pipeline off, %s`, `web/src/__tests__/StudioRoles.test.tsx::with the editorial pipeline off, says that the campaign did not load`

#### Scenario: The campaign did not load
- **WHEN** Studio cannot tell who created the campaign
- **THEN** the decisions stay disabled, the bar says that the campaign did not load and the page offers **Try again**
- **Slice:** S2
- **Tests:** `web/src/__tests__/StudioRoles.test.tsx::says that the campaign did not load, and Try again enables them`

### Requirement: Discard keeps keyboard focus in the decision bar
**Discard changes** SHALL move focus to **Edit text**, or to the draft status when **Edit text** is disabled.

#### Scenario: Approved draft with an unsaved image address
- **WHEN** a member discards it with the keyboard
- **THEN** focus is on the draft status
- **Slice:** S3
- **Tests:** `web/src/__tests__/ImageSlots.test.tsx::keeps keyboard focus in the decision bar after Discard changes on a %s draft (#353)`

### Requirement: The unchecked sources warning has a name
Studio SHALL show `sources_checked_by_macy` with a name in `en-US` and `pt-BR`. **Quality Checklist** SHALL say the state of each check as text, not only with an icon.

#### Scenario: A draft cites a source that Macy did not fetch
- **WHEN** a member opens **Findings** and **Quality Checklist**
- **THEN** the finding reads **Sources Macy did not check** or **Fontes que o Macy não verificou**
- **AND** the check reads **Cited sources checked by Macy** with **Needs attention**, or **Fontes citadas verificadas pelo Macy** with **Requer atenção**
- **Slice:** S3
- **Tests:** `web/src/__tests__/DraftStudioGate2.test.tsx::in %s`
