# admin-ui Delta Specification

## ADDED Requirements

### Requirement: Connect AI opens as a modal over the current screen
`web/` SHALL open Connect AI as a modal dialog over the current screen without changing the screen or its state. The dialog SHALL take focus, SHALL close on `Escape`, on a click outside, and on **Close**, and SHALL dim the background. It SHALL warn when the MCP address has another origin than Studio, and when the MCP host is a loopback address that cloud AI services cannot reach (`M18-04`).

#### Scenario: Connect AI keeps the screen behind it
- **WHEN** a member opens Connect AI from Site & SEO Health and closes it with `Escape`
- **THEN** Site & SEO Health and its path stay, and focus was inside the dialog while it was open
- **Tests:** `tests/e2e/test_marketing_studio_e2e.py::test_j_studio_m18_04_feedback_and_clarity`, `web/src/__tests__/ConnectAI.test.tsx`

#### Scenario: Connect AI warns about a local MCP address
- **WHEN** the MCP address is `https://localhost/mcp` and Studio runs on another origin
- **THEN** Connect AI shows the origin mismatch and says that cloud AI services cannot reach `localhost`
- **Tests:** `tests/e2e/test_marketing_studio_e2e.py::test_j_studio_m18_04_feedback_and_clarity`, `web/src/__tests__/ConnectAI.test.tsx`

### Requirement: Studio explains state and next steps
`web/` SHALL use short menu labels, SHALL offer the languages in a menu, SHALL say why a disabled Campaign **Save** is disabled, SHALL mark required Sources fields and show errors next to them, SHALL link empty Ideas and Drafts screens to the previous step, and SHALL show Features as switches that confirm each change (`M18-04`).

#### Scenario: Menu and language stay readable
- **WHEN** a member opens Studio in `pt-BR`
- **THEN** the menu says Ideias, Rascunhos, SEO, and Configurações, and a language menu lists Português (BR) and English (US)
- **Tests:** `tests/e2e/test_marketing_studio_e2e.py::test_j_studio_m18_04_feedback_and_clarity`, `web/src/__tests__/Home.test.tsx`

#### Scenario: Forms explain what is missing
- **WHEN** an admin opens Campaign with no day picked, or saves a Source with no name
- **THEN** Campaign says to pick at least one day, and Sources shows the error next to the name field
- **Tests:** `tests/e2e/test_marketing_studio_e2e.py::test_j_studio_m18_04_feedback_and_clarity`, `web/src/__tests__/CampaignBrandSettings.test.tsx`, `web/src/__tests__/SourcesSettings.test.tsx`

#### Scenario: Empty screens point to the previous step and switches confirm
- **WHEN** Ideas is empty, or an admin turns a feature on
- **THEN** Ideas offers a link to Runs, and the Features switch confirms **Turned on**
- **Tests:** `tests/e2e/test_marketing_studio_e2e.py::test_j_studio_m18_04_feedback_and_clarity`, `web/src/__tests__/UsabilityPolish.test.tsx`, `web/src/__tests__/AdminSettings.test.tsx`
