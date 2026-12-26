## ADDED Requirements

### Requirement: Studio says what did not load
Studio SHALL show a failed load with what failed and a retry, and SHALL show an empty state only after a successful load (`F19`).

#### Scenario: A list screen did not load
- **WHEN** the runs, drafts or ideas request fails
- **THEN** the screen names the list and offers **Try again**, without its empty state
- **Slice:** S3
- **Tests:** `tests/e2e/test_marketing_studio_e2e.py::test_j_studio_feedback_and_roles`, `web/src/__tests__/StudioFailures.test.tsx`

#### Scenario: A Home lane did not load
- **WHEN** the drafts or ideas request fails
- **THEN** its lanes name the list, show no empty text and the page offers **Try again**
- **Slice:** S3
- **Tests:** `tests/e2e/test_marketing_studio_e2e.py::test_j_studio_feedback_and_roles`, `web/src/__tests__/StudioFailures.test.tsx`

#### Scenario: A settings panel did not load
- **WHEN** the posts, webhooks or members request fails
- **THEN** the panel shows an alert and a retry, without an empty list or a zero count
- **Slice:** S3
- **Tests:** `tests/e2e/test_marketing_studio_e2e.py::test_j_studio_feedback_and_roles`, `web/src/__tests__/StudioFailures.test.tsx`

#### Scenario: The Home checklist did not load
- **WHEN** the sources, brand, apps or posts request fails
- **THEN** the checklist names each one, marks none as not done and offers **Try again**
- **Slice:** S3
- **Tests:** `tests/e2e/test_marketing_studio_e2e.py::test_j_studio_feedback_and_roles`, `web/src/__tests__/StudioFailures.test.tsx`

#### Scenario: Portuguese message
- **WHEN** a list does not load with `pt-BR`
- **THEN** the message is in Portuguese
- **Slice:** S3
- **Tests:** `tests/e2e/test_marketing_studio_e2e.py::test_j_studio_feedback_and_roles`, `web/src/__tests__/StudioFailures.test.tsx`

#### Scenario: Other panels still load after a setup failure
- **WHEN** the brand request fails
- **THEN** webhooks, members and invites load
- **Slice:** S3
- **Tests:** `tests/e2e/test_marketing_studio_e2e.py::test_j_studio_feedback_and_roles`, `web/src/__tests__/SettingsLoadStates.test.tsx`

#### Scenario: Focus moves to Try again
- **WHEN** a failed reload replaces the form that has focus
- **THEN** focus moves to **Try again**
- **Slice:** S3
- **Tests:** `tests/e2e/test_marketing_studio_e2e.py::test_j_studio_settings_load_states`, `web/src/__tests__/SettingsLoadStates.test.tsx`

### Requirement: Studio says why an action failed
Studio SHALL show the reason of a failed action where the member started it.

#### Scenario: Run now fails on Home
- **WHEN** the server refuses a run started on Home
- **THEN** Home shows that the run did not start and why, in `en-US` or `pt-BR`
- **Slice:** S3
- **Tests:** `tests/e2e/test_marketing_studio_e2e.py::test_j_studio_feedback_and_roles`, `web/src/__tests__/StudioFailures.test.tsx`

#### Scenario: A draft does not open
- **WHEN** a draft opened from Home cannot be read
- **THEN** the screen shows that the draft did not open and why
- **Slice:** S3
- **Tests:** `tests/e2e/test_marketing_studio_e2e.py::test_j_studio_feedback_and_roles`, `web/src/__tests__/StudioFailures.test.tsx`

#### Scenario: A publish failed
- **WHEN** a publish fails
- **THEN** the draft shows the reason from the publish answer; a draft with no earlier successful publish says on a later open that publishing failed, without the publisher's error text
- **Slice:** S3
- **Tests:** `tests/e2e/test_marketing_studio_e2e.py::test_j_studio_feedback_and_roles`, `web/src/__tests__/StudioFailures.test.tsx`

#### Scenario: A run was blocked or failed
- **WHEN** a run has a `blocked_reason` or an error
- **THEN** the Runs list shows it
- **Slice:** S3
- **Tests:** `tests/e2e/test_marketing_studio_e2e.py::test_j_studio_feedback_and_roles`, `web/src/__tests__/StudioFailures.test.tsx`

### Requirement: Home gates idea decisions by role
Home SHALL disable **Approve** and **Skip** for a member who may not decide ideas, and say why (`ADR-037`).

#### Scenario: Viewer on Home
- **WHEN** a viewer opens Home with a pending idea
- **THEN** both buttons are disabled with the reason, in `en-US` and `pt-BR`
- **Slice:** S2
- **Tests:** `tests/e2e/test_marketing_studio_e2e.py::test_j_studio_feedback_and_roles`, `web/src/__tests__/StudioRoles.test.tsx`

### Requirement: Connected Apps form follows the saved app
The form SHALL show the saved plugin and settings of the chosen app after they change.

#### Scenario: Preset applied
- **WHEN** a preset changes the chosen app and the reload works
- **THEN** the form shows the preset values without a page reload
- **Slice:** S2
- **Tests:** `tests/e2e/test_marketing_studio_e2e.py::test_j_studio_feedback_and_roles`, `web/src/__tests__/StudioRoles.test.tsx`

### Requirement: Draft Studio gates actions by role and confirms a save
Draft Studio SHALL disable the actions a viewer may not take, say why, and report a save only after the server accepts it (`ADR-037`).

#### Scenario: Viewer in Draft Studio
- **WHEN** a viewer opens a draft
- **THEN** **Edit**, **Publish**, **Approve** and **Decline** are disabled and the screen says why
- **Slice:** S4
- **Tests:** `tests/e2e/test_marketing_studio_e2e.py::test_j_studio_feedback_and_roles`, `web/src/__tests__/DraftStudioGate2.test.tsx`, `web/src/__tests__/StudioRoles.test.tsx`

#### Scenario: A save is refused
- **WHEN** the server refuses a save
- **THEN** the screen does not say that the draft was saved and keeps the text
- **Slice:** S4
- **Tests:** `web/src/__tests__/DraftSafety.test.tsx::shows one message when the save fails`, `web/src/__tests__/DraftSafety.test.tsx::waits for the answer`

### Requirement: Unsaved image slot text is protected
Draft Studio SHALL treat text typed in an image slot and not saved as unsaved work (`#325`).

#### Scenario: Leave with unsaved slot text
- **WHEN** a member types an asset address and opens another screen
- **THEN** the Studio asks first, and **Publish** stays disabled until the text is saved or discarded
- **Slice:** S4
- **Tests:** `tests/e2e/test_marketing_studio_e2e.py::test_j_studio_m18_06_image_slots`, `web/src/__tests__/DraftSafety.test.tsx`, `web/src/__tests__/ImageSlots.test.tsx`

#### Scenario: Text typed during a save
- **WHEN** a member types while the slot save runs
- **THEN** the new text stays and counts as unsaved
- **Slice:** S4
- **Tests:** `web/src/__tests__/ImageSlots.test.tsx::keeps what was typed while the save ran`

### Requirement: A list reload does not undo an action
Studio SHALL keep the result of a run, publish, draft approval or decline, import, new token or feature switch when the following list reload fails or answers with older data.

#### Scenario: The reload fails after an action
- **WHEN** an action works and the reload does not
- **THEN** the screen keeps the result and says that the list did not load
- **Slice:** S4
- **Tests:** `web/src/__tests__/StudioFailures.test.tsx::keeps the publish reason when the list reload after it fails`, `web/src/__tests__/StudioFailures.test.tsx::moves to the next draft after an approve whose list reload fails`, `web/src/__tests__/ImportDraft.test.tsx::opens the imported draft and reports the reload on its own`, `web/src/__tests__/ConnectAI.test.tsx::shows the new token when the list reload fails`

#### Scenario: A feature switch is kept
- **WHEN** a member changes a switch while an older read runs
- **THEN** the switch keeps the saved value and the other switches wait until the save ends
- **Slice:** S4
- **Tests:** `web/src/__tests__/AdminSettings.test.tsx::keeps the saved list when an older read of the workspace answers later`, `web/src/__tests__/AdminSettings.test.tsx::takes no other switch until the save answered`
