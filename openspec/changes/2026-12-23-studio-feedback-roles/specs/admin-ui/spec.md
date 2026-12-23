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
- **Tests:** `tests/e2e/test_marketing_studio_e2e.py::test_j_studio_feedback_and_roles`, `web/src/__tests__/SettingsLoadStates.test.tsx`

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
- **THEN** the draft shows the reason from the publish answer; on a later open it says that publishing failed, without the publisher's error text
- **Slice:** S3
- **Tests:** `tests/e2e/test_marketing_studio_e2e.py::test_j_studio_feedback_and_roles`, `web/src/__tests__/StudioFailures.test.tsx`

#### Scenario: A run was blocked or failed
- **WHEN** a run has a `blocked_reason` or an error
- **THEN** the Runs list shows it
- **Slice:** S3
- **Tests:** `tests/e2e/test_marketing_studio_e2e.py::test_j_studio_feedback_and_roles`, `web/src/__tests__/StudioFailures.test.tsx`

### Requirement: Settings stays truthful around writes
A read or a failed reload SHALL not replace a newer write.

#### Scenario: Older capabilities read
- **WHEN** a capabilities read sent before a toggle returns after it
- **THEN** the toggle stays
- **Slice:** S3
- **Tests:** `tests/e2e/test_marketing_studio_e2e.py::test_j_studio_feedback_and_roles`, `web/src/__tests__/StudioFailures.test.tsx`

#### Scenario: Sources reload pending
- **WHEN** a source change is saved and not yet read again
- **THEN** **Edit** is disabled until the reload ends
- **Slice:** S3
- **Tests:** `tests/e2e/test_marketing_studio_e2e.py::test_j_studio_feedback_and_roles`, `web/src/__tests__/StudioFailures.test.tsx`

#### Scenario: Older reload fails
- **WHEN** the reload of an older write fails while a newer one is pending
- **THEN** the form stays and no message appears
- **Slice:** S3
- **Tests:** `tests/e2e/test_marketing_studio_e2e.py::test_j_studio_feedback_and_roles`, `web/src/__tests__/StudioFailures.test.tsx`

#### Scenario: Saved but not reloaded ends
- **WHEN** a later reload works, with `en-US` or `pt-BR`
- **THEN** the message goes away
- **Slice:** S3
- **Tests:** `tests/e2e/test_marketing_studio_e2e.py::test_j_studio_feedback_and_roles`, `web/src/__tests__/StudioFailures.test.tsx`

#### Scenario: Retry keeps another message
- **WHEN** a panel retry works while a refused write is shown
- **THEN** the refusal stays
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
