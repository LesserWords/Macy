# admin-ui Delta Specification

## ADDED Requirements

### Requirement: The Brief tab repairs an unknown format
Draft Studio SHALL offer the installed formats only when the stored format of the brief is unknown, and SHALL regenerate the brief with the chosen one.

#### Scenario: An editor chooses a format
- **WHEN** an editor regenerates a brief with an unknown format and chooses an installed one
- **THEN** the new brief version has that format and a draft can be written from it
- **Slice:** S2
- **Tests:** `tests/test_issue_329.py::test_api_regenerates_with_the_chosen_format`, `tests/e2e/test_marketing_studio_e2e.py::test_j_studio_brief_unknown_format`

#### Scenario: The tab before a choice
- **WHEN** the Brief tab shows a brief with an unknown format
- **THEN** **Regenerate**, **Revise** and **Write draft** are off and the tab says why
- **Slice:** S2
- **Tests:** `web/src/__tests__/BriefPanel.test.tsx::keeps the actions off until a format is chosen, then regenerates with it`, `web/src/__tests__/BriefPanel.test.tsx::offers the installed formats only when the stored one is unknown`

#### Scenario: The format changes after the cost preview
- **WHEN** an editor changes the format while the cost preview is open
- **THEN** the preview closes
- **Slice:** S2
- **Tests:** `web/src/__tests__/BriefPanel.test.tsx::drops the cost preview when the format changes`

#### Scenario: The choices under a cost preview
- **WHEN** an editor changes the research depth of an open preview, or a preview is loading
- **THEN** the preview closes on the change, and the format and depth stay fixed while it loads
- **Slice:** S2
- **Tests:** `web/src/__tests__/BriefPanel.test.tsx::drops the cost preview when the research depth changes`, `web/src/__tests__/BriefPanel.test.tsx::keeps the format and the depth fixed while the preview is loading`

#### Scenario: A known format
- **WHEN** the stored format is installed
- **THEN** the brief view lists no formats
- **Slice:** S2
- **Tests:** `tests/test_issue_329.py::test_known_format_offers_no_choice`

#### Scenario: A choice that is refused
- **WHEN** the chosen format is unknown, goes with a revision or a known stored format, or comes from a viewer
- **THEN** the services refuse it and no brief version is added
- **Slice:** S2
- **Tests:** `tests/test_issue_329.py::test_bad_format_choice_is_refused`, `tests/test_issue_329.py::test_viewer_cannot_choose_a_format`, `tests/test_issue_329.py::test_known_format_cannot_be_replaced`
