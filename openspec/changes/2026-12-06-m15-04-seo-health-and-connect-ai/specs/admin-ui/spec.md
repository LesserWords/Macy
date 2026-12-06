# admin-ui Delta Specification

## ADDED Requirements

### Requirement: Site & SEO Health screen
The Studio SHALL audit one URL from a single input and show the `A+..F` grade and the three most important fixes, errors before warnings (`F08`, `F19`).

#### Scenario: Marketer audits a page
- **WHEN** a member types a URL and runs the check
- **THEN** the screen shows the grade, a score per category, and **Top 3 fixes** in priority order
- **Tests:** `web/src/__tests__/SeoHealth.test.tsx`, `tests/e2e/test_marketing_studio_e2e.py::test_j_studio_team_editor_and_solo_pocket`

### Requirement: Capability-aware Connect AI drawer
The Studio SHALL show the local `stdio` command when `remote-mcp` is off, and the connector URL, a personal token generator, and starter prompts when it is on (`F21`, `F22`, `ADR-038`).

#### Scenario: Solo mode shows stdio
- **WHEN** `remote-mcp` is not enabled
- **THEN** the drawer shows `macy mcp --transport stdio` and no connector URL
- **Tests:** `web/src/__tests__/ConnectAI.test.tsx`, `tests/e2e/test_marketing_studio_e2e.py::test_j_studio_team_editor_and_solo_pocket`

#### Scenario: Team mode connects remote clients
- **WHEN** `remote-mcp` is enabled and the Studio has a public origin
- **THEN** the drawer shows `<origin>/mcp`, creates a personal token with an IDE config snippet, and lists starter prompts
- **Tests:** `web/src/__tests__/ConnectAI.test.tsx`, `tests/test_m15_04_connect_info.py::test_connect_info_uses_public_origin`
