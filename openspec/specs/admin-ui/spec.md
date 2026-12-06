# admin-ui Specification

## Purpose
Provides the Streamlit administrative interface with bilingual support (pt-BR and en-US) and user locale persistence.

## Requirements

### Requirement: Bilingual admin UI with persistent user locale
The system SHALL present UI labels in Portuguese (Brazil) or English according to user preference, stored in the database.

#### Scenario: Switching UI language updates labels and persists
- **WHEN** a user selects a different UI language in the interface
- **THEN** interface reloads with translated labels and preference is stored in users.ui_locale

#### Scenario: UI locale is independent of campaign content language
- **WHEN** a user views an en-US campaign in a pt-BR UI session
- **THEN** admin chrome is in Portuguese while campaign content and outputs remain in English

### Requirement: Translation catalog completeness gate
The system SHALL verify via automated CI checks that all user-facing UI message strings are fully translated in both `pt_BR` and `en_US` message catalogues with zero fuzzy entries.

#### Scenario: Untranslated string fails CI gate
- **WHEN** a message catalog contains untranslated or fuzzy strings
- **THEN** the translation check script exits with a non-zero status

### Requirement: Locale-aware date and currency formatting
The system SHALL format dates and monetary amounts according to the active UI locale while retaining USD currency units.

#### Scenario: Format dates and currency for pt-BR and en-US
- **WHEN** displaying dates and currency in pt-BR
- **THEN** dates use DD/MM/YYYY and monetary amounts use comma decimal separators
- **WHEN** displaying dates and currency in en-US
- **THEN** dates use MM/DD/YYYY and monetary amounts use period decimal separators

### Requirement: End-to-end live journey coverage J0–J8 with budget guard
The system SHALL provide a Playwright live E2E suite covering journeys `J0` through `J8` (`J0` auth/isolation, `J1` campaign settings/i18n, `J2` sources, `J3` research/scoring report, `J4` Gate 1 topic approval & brief, `J5` draft & quality evaluation with `lingua` check, `J6` Gate 2 approval & draft-mode publishing, `J7` topic and draft rejection paths, `J8` integrations, Standard Webhooks delivery, and SSRF private-IP refusal) enforced by a per-run budget cap guard (`ADR-018`, `PRD §9.6`).

#### Scenario: Live E2E suite executes J0–J8 within the campaign spend cap
- **WHEN** the live E2E suite runs against the staging/Compose stack
- **THEN** journeys `J0` through `J8` pass and `BudgetGuard` verifies cumulative spend does not exceed the campaign cap

### Requirement: Capability-filtered sidebar and integration surfaces
The Admin UI (`app.py`) SHALL dynamically filter sidebar navigation tabs and required integration port prompts based on the active workspace's `enabled_capabilities` (`ADR-029`, `F22 AC2`).

#### Scenario: Disabling editorial-pipeline hides editorial screens from sidebar navigation
- **WHEN** an authenticated workspace user views the Admin UI for a workspace with only `["core-compliance", "seo-audit"]` enabled
- **THEN** sidebar navigation displays **Dashboard**, **SEO & GEO Audit**, and workspace settings while omitting **Weekly Report**, **Draft Review**, **Campaigns**, and **Sources**

### Requirement: Bilingual 3-step first-boot setup wizard and J-POCKET E2E
The Admin UI (`app.py`) SHALL display a bilingual (`pt-BR`/`en-US`) 3-step First-Boot Setup Wizard whenever `list_workspaces()` is empty, allowing users to create an owner account, toggle capability plugins, select an integration stack preset, and auto-seed from a website URL, covered by offline E2E journey `J-POCKET` (`ADR-031`, `F22 AC8`).

#### Scenario: J-POCKET offline E2E completes 3-step onboarding and runs a filtered UI audit
- **WHEN** `tests/e2e/test_j_pocket_onboarding.py` launches the UI against an empty database with `AUTH_MODE=local` and completes Steps 1–3 selecting `core-compliance` + `seo-audit`, `pocket_free`, and a mock website URL
- **THEN** the workspace dashboard loads with editorial sidebar tabs hidden, runs a single-URL audit cleanly with zero `[data-testid="stException"]` errors, and all wizard strings pass `check_translations.py`

### Requirement: Capability-gated Team & Invites panel and Magic Invite redemption screen
The Admin UI SHALL render a bilingual (`pt-BR` and `en-US`) **Team & Invites** panel when `team-collab` is enabled (omitting it when disabled in Solo Pocket) and SHALL render an invite acceptance screen whenever `?invite=<token>` is present in query parameters (`ADR-029`, `ADR-037`, `F19`).

#### Scenario: Invited editor redeems Magic Invite link in browser and approves content
- **WHEN** an `admin` generates an invite link in **Team & Invites** and the invited `editor` opens `?invite=<token>` and submits their password
- **THEN** the `editor` joins the workspace, can approve Gate 1 and Gate 2 items, and remains blocked from saving Integrations

### Requirement: Capability-aware Marketing Studio Shell, Home, and Content Ideas SPA
`web/` SHALL provide a bilingual (`pt-BR`/`en-US`) React + TypeScript SPA with capability- and role-filtered navigation, a **Home** hub (action cards and monthly budget bar), and a **Content Ideas** queue (traffic-light relevance badges, 1-click **Approve** / **Skip**, bulk-skip, and collapsed advanced details), compiled into static `web/dist` assets served by `engine/api` (`ADR-036`).

#### Scenario: Navigation adapts to capabilities/role and Home/Ideas render plain-language controls
- **WHEN** `seo-audit` or `editorial-pipeline` is disabled or the signed-in role is `editor` or `viewer`
- **THEN** disabled capability tabs and **Workspace Settings** are omitted, `pt-BR.json` and `en-US.json` share identical keys, **Home** displays budget & action cards, and **Content Ideas** supports 1-click **Approve**, **Skip**, and bulk-skip

### Requirement: Draft Studio screen with inline edit and 3-tab inspector
`web/` SHALL provide a **Draft Studio** screen that edits title, meta description, and body without showing YAML frontmatter, and an inspector with **Fact Check** (source badge per claim), **Quality Checklist** (plain-language items and **Ask AI to Fix**), and **Publish** (confirmation dialog). `engine/api` SHALL serve `GET`/`PATCH /api/v1/drafts/{id}` and `POST /api/v1/drafts/{id}/check`, `/fix`, `/publish`, each calling one `engine.services` function (`ADR-036`).

#### Scenario: Draft routes read, edit, check, fix, and publish through services
- **WHEN** a signed-in `editor` opens, edits, checks, fixes, and publishes a draft through `/api/v1/drafts/{id}`
- **THEN** each route returns the service result, writes need the CSRF header, and the read view holds no YAML frontmatter
- **Tests:** `tests/test_m15_03_draft_studio_api.py::test_draft_studio_routes_roundtrip`

#### Scenario: Viewer cannot change a draft
- **WHEN** a `viewer` calls edit, check, fix, or publish
- **THEN** the API returns `403` `PERMISSION_DENIED` and the draft does not change
- **Tests:** `tests/test_m15_03_draft_studio_api.py::test_viewer_cannot_change_draft`

#### Scenario: Budget errors show as plain language
- **WHEN** a fix or check stops on a budget cap
- **THEN** the API returns `402` `BUDGET_CAP_EXCEEDED` with a recovery hint and no stack trace
- **Tests:** `tests/test_m15_03_draft_studio_api.py::test_budget_cap_is_plain_language`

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
