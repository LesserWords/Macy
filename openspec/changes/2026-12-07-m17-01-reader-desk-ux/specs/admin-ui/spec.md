# admin-ui Delta Specification

## RENAMED Requirements

- FROM: `### Requirement: Draft Studio screen with inline edit and 3-tab inspector`
- TO: `### Requirement: Draft Studio reading mode with decision bar and inspector`

## MODIFIED Requirements

### Requirement: Capability-aware Marketing Studio Shell, Home, and Content Ideas SPA
`web/` SHALL provide a bilingual (`pt-BR`/`en-US`) React + TypeScript SPA with capability- and role-filtered top navigation, a **Desk** home (pipeline lanes, counts, and a monthly budget meter), and a **Content Ideas** queue (match badges, 1-click **Approve** / **Skip**, bulk approve and skip, and a **Why this score?** breakdown), compiled into static `web/dist` assets served by `engine/api` (`ADR-036`, `M17-01`).

#### Scenario: Navigation adapts to capabilities/role and Home/Ideas render plain-language controls
- **WHEN** `seo-audit` or `editorial-pipeline` is disabled or the signed-in role is `editor` or `viewer`
- **THEN** disabled capability tabs and **Workspace Settings** are omitted, `pt-BR.json` and `en-US.json` share identical keys, **Home** displays the Desk and budget, and **Content Ideas** supports 1-click **Approve**, **Skip**, and bulk decisions
- **Tests:** `web/src/__tests__/Home.test.tsx`, `web/src/__tests__/ContentIdeas.test.tsx`, `web/src/__tests__/i18n.test.ts`, `tests/test_m16_01_admin_api.py::test_capability_switchboard_updates_navigation_live`, `tests/e2e/test_marketing_studio_e2e.py::test_j_studio_team_editor_and_solo_pocket`

#### Scenario: Desk shows the pipeline at a glance
- **WHEN** a member opens Home
- **THEN** ideas and drafts appear as cards in the lanes Ideas, Writing, Your review, Ready, and Published; declined drafts leave the board; each lane shows its count; an idea card approves or skips in one click; a draft card opens the draft; an empty desk shows a first-run card that starts a run
- **Tests:** `web/src/__tests__/UsabilityPolish.test.tsx`, `tests/e2e/test_marketing_studio_e2e.py::test_j_studio_reader_desk_journey`

### Requirement: Draft Studio reading mode with decision bar and inspector
`web/` SHALL open a draft in reading mode (title, search description, and the body rendered from Markdown with numbered markers on sourced claims) and SHALL keep a sticky decision bar with status, quality score, sourced-fact count, reading time, **Approve**, **Approve & next**, and **Publish** (native modal confirmation). **Edit text** SHALL show the title, meta description, and body fields without YAML frontmatter. The inspector SHALL have **Fact Check** (source badge per claim) and **Quality Checklist** (plain-language items, **Ask AI to Fix**, and **Ask AI to fix all**). `engine/api` SHALL serve `GET`/`PATCH /api/v1/drafts/{id}` and `POST /api/v1/drafts/{id}/check`, `/fix`, `/publish`, each calling one `engine.services` function (`ADR-036`, `M17-01`).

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
- **Tests:** `tests/test_m15_03_draft_studio_api.py::test_budget_cap_is_plain_language`, `web/src/__tests__/DraftStudio.test.tsx`

#### Scenario: Draft opens for reading, not editing
- **WHEN** a member opens a draft
- **THEN** Studio shows the rendered article and no form fields; lists, emphasis, and `http`/`https` links render; `javascript:` links render as text; a claim found in the body gets a numbered marker tied to its source; **Edit text** shows the fields and **Save changes** sends only changed fields
- **Tests:** `web/src/__tests__/DraftStudio.test.tsx`, `web/src/__tests__/UsabilityPolish.test.tsx`, `tests/e2e/test_marketing_studio_e2e.py::test_j_studio_team_editor_and_solo_pocket`

#### Scenario: Decisions stay in reach
- **WHEN** a draft is ready for review
- **THEN** **Approve** and **Publish** stay in the sticky decision bar, **Approve & next** opens the next draft waiting for review, **Ask AI to fix all** sends every finding in one request, and **Publish** asks for confirmation in a modal dialog that `Escape` closes
- **Tests:** `web/src/__tests__/DraftStudio.test.tsx`, `web/src/__tests__/UsabilityPolish.test.tsx`, `tests/e2e/test_marketing_studio_e2e.py::test_j_studio_reader_desk_journey`

### Requirement: Site & SEO Health screen
The Studio SHALL audit one URL from a single input and show the `A+..F` grade, the three most important fixes (errors before warnings) above the category breakdown, and a meter per category (`F08`, `F19`, `M17-01`).

#### Scenario: Marketer audits a page
- **WHEN** a member types a URL and runs the check
- **THEN** the screen shows the grade, **Top 3 fixes** in priority order, and then a meter per category
- **Tests:** `web/src/__tests__/SeoHealth.test.tsx`, `web/src/__tests__/UsabilityPolish.test.tsx`, `tests/e2e/test_marketing_studio_e2e.py::test_j_studio_team_editor_and_solo_pocket`

### Requirement: Capability-aware Connect AI drawer
The Studio SHALL show the local `stdio` command when `remote-mcp` is off, and the connector URL, a personal token generator, and starter prompts when it is on, as a 3-step checklist with copy buttons that confirm with a **Copied** message (`F21`, `F22`, `ADR-038`, `M17-01`).

#### Scenario: Solo mode shows stdio
- **WHEN** `remote-mcp` is not enabled
- **THEN** the drawer shows `macy mcp --transport stdio` and no connector URL
- **Tests:** `web/src/__tests__/ConnectAI.test.tsx`, `tests/e2e/test_marketing_studio_e2e.py::test_j_studio_team_editor_and_solo_pocket`

#### Scenario: Team mode connects remote clients
- **WHEN** `remote-mcp` is enabled and the Studio has a public origin
- **THEN** the drawer shows `<origin>/mcp`, creates a personal token with an IDE config snippet, and lists starter prompts
- **Tests:** `web/src/__tests__/ConnectAI.test.tsx`, `tests/test_m15_04_connect_info.py::test_connect_info_uses_public_origin`

#### Scenario: Steps and copy feedback in both languages
- **WHEN** a member opens Connect AI in `en-US` or `pt-BR`, in Solo or Team mode
- **THEN** the drawer shows three numbered steps, and a copy button writes the value to the clipboard and shows **Copied**
- **Tests:** `web/src/__tests__/UsabilityPolish.test.tsx`, `tests/e2e/test_marketing_studio_e2e.py::test_j_studio_reader_desk_journey`

## ADDED Requirements

### Requirement: Faster Gate 1 triage in Content Ideas
Content Ideas SHALL show each idea's headline, summary, angle, keyword, funnel stage, source link, publication date (marked when not verified), and a **Why this score?** list of the six criteria with score and evidence, and SHALL let a member decide many ideas quickly: **Approve recommended** approves every idea the API flags `is_recommended`, selected ideas approve or skip in one action, and `J`/`K` move focus while `A` approves and `S` skips the focused idea (`F09`, `F10`, `M17-01`).

#### Scenario: Member reads why an idea scored
- **WHEN** a member opens **Why this score?** on an idea
- **THEN** the card shows the angle, keyword, and funnel stage, and Studio lists novelty, audience fit, brand fit, competitor gap, trend, and urgency, each with a 0–10 score and its evidence sentence
- **Tests:** `web/src/__tests__/UsabilityPolish.test.tsx`, `tests/e2e/test_marketing_studio_e2e.py::test_j_studio_reader_desk_journey`

#### Scenario: Member approves the recommended set in one click
- **WHEN** a member clicks **Approve recommended (N)**
- **THEN** Studio sends one approval per recommended idea, and those cards leave the list
- **Tests:** `web/src/__tests__/UsabilityPolish.test.tsx`, `tests/e2e/test_marketing_studio_e2e.py::test_j_studio_reader_desk_journey`

#### Scenario: Member triages with the keyboard
- **WHEN** focus is in the idea list and the member presses `J`, `K`, `A`, or `S`
- **THEN** focus moves to the next or previous card, or the focused idea is approved or skipped; keys typed into a field do nothing
- **Tests:** `web/src/__tests__/UsabilityPolish.test.tsx`, `tests/e2e/test_marketing_studio_e2e.py::test_j_studio_reader_desk_journey`

### Requirement: Workspace Settings as a deck of tiles
Workspace Settings SHALL show one tile per section (Campaign, Trusted Sources, Brand Voice, Connected Apps, Webhooks, Features and team) with a one-line summary, and SHALL show a section's form only after its tile is opened, one at a time (`F19`, `M17-01`).

#### Scenario: Admin opens one form at a time
- **WHEN** an admin opens Workspace Settings and clicks the **Campaign** tile, then the **Brand Voice** tile
- **THEN** no form shows before the first click, the Campaign form shows after it, and the Brand Voice form replaces it
- **Tests:** `web/src/__tests__/UsabilityPolish.test.tsx`, `web/src/__tests__/SettingsCards.test.tsx`, `tests/e2e/test_j_team_invites.py::test_j_team_invite_redemption_and_editor_workflow`

### Requirement: Studio design tokens come from DESIGN.md
Studio colours, type, radii, and spacing SHALL come from `web/DESIGN.md` through the `@google/design.md` CLI, CI SHALL lint that file, the generated `web/src/design-tokens.css` SHALL match it, and Studio fonts SHALL be bundled with no font CDN (`ADR-044`, `M17-01`).

#### Scenario: Token drift fails the build
- **WHEN** a colour in `web/DESIGN.md` and `web/src/design-tokens.css` differ, a spacing token reuses a Tailwind size word, or a page loads a font from a CDN
- **THEN** the test suite fails
- **Tests:** `tests/test_m17_01_design_tokens.py::test_generated_css_matches_design_md`, `tests/test_m17_01_design_tokens.py::test_spacing_tokens_do_not_shadow_tailwind_sizes`, `tests/test_m17_01_design_tokens.py::test_fonts_are_bundled_not_fetched`, `tests/test_m17_01_design_tokens.py::test_ci_lints_design_md`

### Requirement: Studio motion explains change and respects reduced motion
Studio SHALL animate only in answer to a user action (a card leaving a lane, a card opening into its detail, a settings tile opening) plus one Desk entrance, using the View Transitions API, and SHALL update without animation when the browser lacks the API or the user prefers reduced motion (`ADR-044`, `M17-01`).

#### Scenario: Reduced motion turns transitions off
- **WHEN** `prefers-reduced-motion: reduce` matches
- **THEN** state updates apply without `document.startViewTransition`
- **Tests:** `web/src/__tests__/UsabilityPolish.test.tsx`, `tests/e2e/test_marketing_studio_e2e.py::test_j_studio_reader_desk_journey`

### Requirement: Release-check fixes for quick setups and runs
Studio SHALL show quick setup names and descriptions from its own `pt-BR` and `en-US` catalogue by preset name, using the API text only for an unknown preset, and **Runs** SHALL refresh the run list every 5 seconds while a run is `queued` or `running` (`F19`, `M17-01`, `v0.6.0` release check #97).

#### Scenario: Quick setups follow the Studio language
- **WHEN** a member opens the Onboarding Wizard or **Connected Apps** in `pt-BR`
- **THEN** each quick setup shows its `pt-BR` name and description, not the English API text
- **Tests:** `web/src/__tests__/UsabilityPolish.test.tsx`, `web/src/__tests__/ConnectedApps.test.tsx`, `tests/test_m17_01_release_findings.py::test_studio_catalogue_names_every_api_preset`

#### Scenario: Run status updates without a reload
- **WHEN** the run list holds a `queued` or `running` run
- **THEN** Studio reloads the list every 5 seconds and stops when no run is active
- **Tests:** `web/src/__tests__/UsabilityPolish.test.tsx`, `tests/e2e/test_marketing_studio_e2e.py::test_j_studio_reader_desk_journey`

### Requirement: Studio accessibility gate
The J-STUDIO journey SHALL run `axe-core` on Desk, Content Ideas, Draft Studio, Site & SEO Health, and Connect AI, and SHALL fail on any serious or critical violation (`M17-01`).

#### Scenario: Five views pass axe
- **WHEN** J-STUDIO signs in as an editor and opens each of the five views
- **THEN** `axe-core` reports zero serious or critical violations
- **Tests:** `tests/e2e/test_marketing_studio_e2e.py::test_j_studio_views_have_no_serious_axe_violations`
