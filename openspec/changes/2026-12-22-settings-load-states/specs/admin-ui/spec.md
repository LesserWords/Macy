## ADDED Requirements

### Requirement: Studio settings panels show a form only for loaded values
Studio SHALL show the Campaign, Sources, Brand and Connected Apps forms of a workspace only after their values load, and SHALL show a failed load as an alert with a retry, never as an empty form (`F19`, `ADR-044`).

#### Scenario: Brand profile did not load
- **WHEN** the brand request fails, or the capabilities request fails before any request loaded the profile
- **THEN** the Brand panel shows an alert that names the brand voice and a retry, no form, and no "No brand voice yet" summary
- **Slice:** S1
- **Tests:** `tests/e2e/test_marketing_studio_e2e.py::test_j_studio_settings_load_states`, `web/src/__tests__/SettingsLoadStates.test.tsx`

#### Scenario: Workspace with no brand profile
- **WHEN** the brand request returns no profile
- **THEN** the Brand panel shows the empty form
- **Slice:** S1
- **Tests:** `tests/e2e/test_marketing_studio_e2e.py::test_j_studio_settings_load_states`, `web/src/__tests__/SettingsLoadStates.test.tsx`

#### Scenario: One failure does not hide the others
- **WHEN** the campaign request fails and the brand request works
- **THEN** the Brand panel shows the saved profile
- **Slice:** S1
- **Tests:** `tests/e2e/test_marketing_studio_e2e.py::test_j_studio_settings_load_states`, `web/src/__tests__/SettingsLoadStates.test.tsx`

#### Scenario: Connected apps did not load
- **WHEN** the integrations request fails
- **THEN** the Connected Apps panel shows an alert with a retry and no control that changes apps
- **Slice:** S1
- **Tests:** `tests/e2e/test_marketing_studio_e2e.py::test_j_studio_settings_load_states`, `web/src/__tests__/SettingsLoadStates.test.tsx`

#### Scenario: Values that could not be confirmed
- **WHEN** a save works but the reload fails, or editorial is turned on and the campaign request fails
- **THEN** the panel shows the alert, not a form
- **Slice:** S1
- **Tests:** `tests/e2e/test_marketing_studio_e2e.py::test_j_studio_settings_load_states`, `web/src/__tests__/SettingsLoadStates.test.tsx`

#### Scenario: Retry keeps keyboard focus
- **WHEN** a member presses **Try again** in a failed panel
- **THEN** the button stays with `aria-disabled` while the retry runs, keeps focus if it fails, and focus moves to the loaded form if it works
- **Slice:** S1
- **Tests:** `tests/e2e/test_marketing_studio_e2e.py::test_j_studio_settings_load_states`, `web/src/__tests__/SettingsLoadStates.test.tsx`

#### Scenario: The panel message differs from the banner
- **WHEN** the top banner and a panel show a failed load, in `en-US` or `pt-BR`
- **THEN** the panel message names what did not load and differs from the banner message
- **Slice:** S1
- **Tests:** `tests/e2e/test_marketing_studio_e2e.py::test_j_studio_settings_load_states`, `web/src/__tests__/SettingsLoadStates.test.tsx`

#### Scenario: Trusted sources did not load
- **WHEN** the sources request fails
- **THEN** the Sources panel shows an alert with a retry, no form and no count of sources
- **Slice:** S1
- **Tests:** `tests/e2e/test_marketing_studio_e2e.py::test_j_studio_settings_load_states`, `web/src/__tests__/SettingsLoadStates.test.tsx`

#### Scenario: A save that is refused, or overtaken
- **WHEN** a save is refused, or a read sent before a newer save returns after it
- **THEN** a refused save changes no panel, and the older read changes no value
- **Slice:** S1
- **Tests:** `tests/e2e/test_marketing_studio_e2e.py::test_j_studio_settings_load_states`, `web/src/__tests__/SettingsLoadStates.test.tsx`

#### Scenario: Saved but not reloaded
- **WHEN** a save works and its reload fails
- **THEN** the page says the change was saved but did not reload, in `en-US` and `pt-BR`
- **Slice:** S1
- **Tests:** `tests/e2e/test_marketing_studio_e2e.py::test_j_studio_settings_load_states`, `web/src/__tests__/SettingsLoadStates.test.tsx`
