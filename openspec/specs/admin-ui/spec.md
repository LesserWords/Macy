# admin-ui Specification

## Purpose
Provides the Streamlit administrative interface with bilingual support (pt-BR and en-US) and user locale persistence.

## Requirements

### Requirement: Bilingual admin UI with persistent user locale
Studio SHALL present labels in Portuguese (Brazil) or English (US) and SHALL store the user's choice in `users.ui_locale` through `PUT /api/v1/auth/me/locale`. After sign-in, Studio SHALL apply the stored language. The UI language SHALL NOT change the campaign content language.

#### Scenario: Switching UI language updates labels and persists
- **WHEN** a signed-in user switches the Studio language
- **THEN** Studio saves the choice, `GET /api/v1/auth/me` returns it, and an unsupported value or a request without the CSRF header is refused
- **Tests:** `tests/test_m16_03_streamlit_leftovers.py::test_studio_saves_the_ui_language`

#### Scenario: UI locale is independent of campaign content language
- **WHEN** a user saves `en-US` as the UI language for a workspace with a `pt-BR` campaign
- **THEN** the campaign content language stays `pt-BR`
- **Tests:** `tests/test_m16_03_streamlit_leftovers.py::test_studio_saves_the_ui_language`

### Requirement: End-to-end live journey coverage J0–J8 with budget guard
The system SHALL provide a Playwright live E2E suite covering journeys `J0` through `J8` (`J0` auth/isolation, `J1` campaign settings/i18n, `J2` sources, `J3` research/scoring report, `J4` Gate 1 topic approval & brief, `J5` draft & quality evaluation with `lingua` check, `J6` Gate 2 approval & draft-mode publishing, `J7` topic and draft rejection paths, `J8` integrations, Standard Webhooks delivery, and SSRF private-IP refusal) enforced by a per-run budget cap guard (`ADR-018`, `PRD §9.6`).

#### Scenario: Live E2E suite executes J0–J8 within the campaign spend cap
- **WHEN** the live E2E suite runs against the staging/Compose stack
- **THEN** journeys `J0` through `J8` pass and `BudgetGuard` verifies cumulative spend does not exceed the campaign cap

### Requirement: Bilingual 3-step first-boot setup wizard and J-POCKET E2E
Studio SHALL display a bilingual (`pt-BR`/`en-US`) 3-step Onboarding Wizard instead of sign-in while no workspace exists, allowing users to create an admin account, toggle capability plugins, select an integration stack preset, and auto-seed from a website URL, covered by offline E2E journey `J-POCKET` (`ADR-031`, `F22 AC8`).

#### Scenario: J-POCKET offline E2E completes 3-step onboarding and runs a filtered UI audit
- **WHEN** `J-POCKET` completes the three wizard steps with `pocket_free` and the editorial pipeline off
- **THEN** Macy creates the admin, workspace, capabilities, and preset apps, opens a session, refuses a second setup, hides editorial screens, and runs a single-URL audit without an unhandled error
- **Tests:** `tests/e2e/test_j_pocket_onboarding.py::test_j_pocket_setup_wizard_and_path_b_stateless_smoke`, `tests/test_m16_02_onboarding_api.py::test_first_boot_wizard_sets_up_workspace_and_signs_in`

### Requirement: Capability-gated Team & Invites panel and Magic Invite redemption screen
Studio SHALL show the **Team** section of Workspace Settings when `team-collab` is enabled and SHALL show the join page whenever `?invite=<token>` is present (`ADR-029`, `ADR-037`, `F19`).

#### Scenario: Invited editor redeems Magic Invite link in browser and approves content
- **WHEN** an `admin` sends an invite from Workspace Settings and the invited `editor` opens the link and submits a password
- **THEN** the `editor` joins the workspace, can approve content ideas, and remains blocked from saving Connected Apps
- **Tests:** `tests/e2e/test_j_team_invites.py::test_j_team_invite_redemption_and_editor_workflow`, `tests/test_m16_02_join_api.py::test_join_creates_account_with_password_and_signs_in`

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
`web/` SHALL open a draft in reading mode (title, search description, and Markdown body with numbered source markers) and SHALL keep a sticky decision bar with status, quality score, sourced facts, reading time, **Approve**, **Approve & next**, and **Publish**. **Edit text** SHALL show the fields without YAML frontmatter. The inspector SHALL have **Fact Check** (source badge per claim) and **Quality Checklist** (plain-language items with **Ask AI to Fix**) (`ADR-036`, `M17-01`).

#### Scenario: Draft opens for reading, not editing
- **WHEN** a member opens a draft
- **THEN** Studio shows the rendered article and no form fields; lists, emphasis, and `http`/`https` links render; `javascript:` links render as text; a claim found in the body gets a numbered marker tied to its source; **Edit text** shows the fields and **Save changes** sends only changed fields
- **Tests:** `web/src/__tests__/DraftStudio.test.tsx`, `web/src/__tests__/UsabilityPolish.test.tsx`, `tests/e2e/test_marketing_studio_e2e.py::test_j_studio_team_editor_and_solo_pocket`

#### Scenario: Decisions stay in reach
- **WHEN** a draft is ready for review
- **THEN** **Approve** and **Publish** stay in the sticky decision bar, **Approve & next** opens the next draft waiting for review, **Ask AI to fix all** sends every finding in one request, and **Publish** asks for confirmation in a modal dialog that `Escape` closes
- **Tests:** `web/src/__tests__/DraftStudio.test.tsx`, `web/src/__tests__/UsabilityPolish.test.tsx`, `tests/e2e/test_marketing_studio_e2e.py::test_j_studio_reader_desk_journey`

### Requirement: Draft Studio API routes
`engine/api` SHALL serve `GET`/`PATCH /api/v1/drafts/{id}` and `POST /api/v1/drafts/{id}/check`, `/fix`, `/publish`, each calling one `engine.services` function (`ADR-036`, `M17-01`).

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

### Requirement: Studio workspace switcher with a safe role default
The Studio SHALL let a member of more than one workspace switch the active workspace, SHALL receive workspace roles from the API only as `admin`, `editor`, or `viewer`, and SHALL show `viewer` navigation for any other role (`F01`, `F19`, `ADR-037`).

#### Scenario: Member of two workspaces switches in Studio
- **WHEN** a user who belongs to two workspaces signs in to Studio and picks the second workspace in the sidebar
- **THEN** Studio loads Home, Drafts, and Content Ideas for that workspace and shows the navigation for the user's role there
- **Tests:** `tests/test_m16_01_studio_workspaces.py::test_me_lists_every_workspace_with_normalized_roles`, `web/src/__tests__/WorkspaceSwitcher.test.tsx`

#### Scenario: Unknown role gets viewer navigation
- **WHEN** a workspace role is missing or is not `admin` or `editor`
- **THEN** Studio hides admin-only navigation such as Settings
- **Tests:** `tests/test_m16_01_studio_workspaces.py::test_me_lists_every_workspace_with_normalized_roles`, `web/src/__tests__/WorkspaceSwitcher.test.tsx`

### Requirement: Connect AI lists and revokes personal tokens
The Connect AI drawer SHALL list the caller's active personal MCP tokens for the workspace and SHALL revoke a token at once when the user selects **Revoke** (`F21`, `ADR-038`).

#### Scenario: Revoke ends a token at once
- **WHEN** a user revokes a personal token in the Connect AI drawer
- **THEN** the token leaves the list and the next MCP call with it fails with `401`
- **Tests:** `tests/test_m16_01_studio_workspaces.py::test_studio_lists_and_revokes_personal_tokens`, `tests/e2e/test_marketing_studio_e2e.py::test_j_studio_team_editor_and_solo_pocket`, `web/src/__tests__/ConnectAI.test.tsx`

### Requirement: Studio admin settings API is admin-only through the action policy
The Studio API SHALL serve workspace settings under `/api/v1/admin/*`, SHALL call only admin-tier services from the action policy table for those routes, and SHALL add no route-level role checks (`ADR-037`, `H1-02`).

#### Scenario: Editor and viewer are refused every admin route
- **WHEN** an `editor` or `viewer` calls any `/api/v1/admin/*` route
- **THEN** the API returns `403` with code `PERMISSION_DENIED`, and a new admin route without a guard case fails the contract test
- **Tests:** `tests/test_m16_01_admin_api.py::test_admin_routes_refuse_editor_and_viewer`

### Requirement: Studio Workspace Settings switchboard and Team & Invites
Studio SHALL let an admin switch optional capabilities on or off with `core-compliance` locked on, SHALL update the navigation without a restart, and SHALL let the admin invite, revoke invites, change member roles, and remove members while `team-collab` is on (`ADR-029`, `ADR-042`, `F19`).

#### Scenario: Switching a capability updates navigation at once
- **WHEN** an admin turns `seo-audit` on or off in Workspace Settings
- **THEN** the next Home load reports the new capability list and the sidebar shows or hides **Site & SEO Health**; an unknown capability is refused with `400`
- **Tests:** `tests/test_m16_01_admin_api.py::test_capability_switchboard_updates_navigation_live`, `web/src/__tests__/AdminSettings.test.tsx`

#### Scenario: Admin manages team members and invites
- **WHEN** an admin with `team-collab` on sends an invite, revokes it, changes a member role, or removes a member
- **THEN** Studio shows the invite link once and the members list shows the new roles; the Team section is hidden while `team-collab` is off
- **Tests:** `tests/test_m16_01_admin_api.py::test_admin_manages_team_and_invites`, `web/src/__tests__/AdminSettings.test.tsx`

### Requirement: Studio campaign settings use a friendly schedule and strategy presets
Studio SHALL let an admin set the campaign schedule by weekdays and time instead of a cron string, SHALL offer strategy presets whose scoring weights sum to `100`, and SHALL rely on the service to reject an invalid cron line or weight set (`F02`, `F03`, `ADR-014`).

#### Scenario: Every Monday at 9:00 AM becomes a valid cron line
- **WHEN** an admin picks Monday and 09:00 and the **Growth / SEO** preset, then saves
- **THEN** the campaign stores `0 9 * * 1` and the preset weights; a weight set that does not sum to `100` or an invalid cron line is refused with `400`
- **Tests:** `tests/test_m16_01_campaign_brand_api.py::test_campaign_saves_friendly_schedule_and_strategy_weights`, `web/src/__tests__/CampaignBrandSettings.test.tsx`

### Requirement: Studio Brand Voice settings with banned-word chips and YAML
Studio SHALL let an admin edit voice and positioning, manage banned words as chips, and import or export the brand profile as `.yaml` under **Advanced** (`F03`, `ADR-014`).

#### Scenario: Chips save and YAML round-trips
- **WHEN** an admin adds or removes banned-word chips and saves, or exports, edits, and imports the YAML
- **THEN** the current brand profile shows the change; a blank voice is refused with `400`
- **Tests:** `tests/test_m16_01_campaign_brand_api.py::test_brand_voice_chips_and_yaml_roundtrip`, `web/src/__tests__/CampaignBrandSettings.test.tsx`

### Requirement: Studio Trusted Sources settings
Studio SHALL let an admin list trusted sources, switch each on or off, and add or edit a source through admin-tier services, and SHALL refuse a duplicate domain or invalid values with `400` (`F04`, `ADR-014`).

#### Scenario: Admin adds, edits, and switches off a source
- **WHEN** an admin adds a source, edits its name, and switches it off in Workspace Settings
- **THEN** the sources list shows the new name as off; adding the same domain again is refused with `400`
- **Tests:** `tests/test_m16_01_sources_api.py::test_admin_adds_edits_and_toggles_sources`, `tests/test_m16_01_admin_api.py::test_admin_routes_refuse_editor_and_viewer`, `web/src/__tests__/SourcesSettings.test.tsx`

### Requirement: Studio Runs screen
Studio SHALL let an `admin` or `editor` start a run for the active campaign and SHALL show every member the run history with status, stage, and cost; a `viewer` SHALL NOT start a run (`F18`, `H1-02`).

#### Scenario: Editor starts a run and a viewer cannot
- **WHEN** an editor selects **Run now** and a viewer tries the same
- **THEN** the run shows in the history as queued, a second start returns `409`, and the viewer gets `403`
- **Tests:** `tests/test_m16_02_runs_crawl_gate1.py::test_runs_start_history_and_viewer_refusal`, `web/src/__tests__/RunsAndCrawl.test.tsx`

### Requirement: Studio site crawl mode
Site & SEO Health SHALL offer a whole-site mode that calls `services.run_site_crawl` within the `ADR-028` page caps.

#### Scenario: Crawl request above the cap
- **WHEN** a member asks for a 200-page crawl of a 25-page site
- **THEN** Studio crawls 20 pages, saves the site audit, and shows the grade and the crawl findings
- **Tests:** `tests/test_m16_02_runs_crawl_gate1.py::test_site_crawl_mode_respects_free_plan_cap`, `web/src/__tests__/RunsAndCrawl.test.tsx`

### Requirement: Gate 1 approval creates the brief
Approving an idea in Studio Content Ideas SHALL create its brief when the workspace has a brand profile, as the Streamlit Weekly Report does (`F10`, `F12`).

#### Scenario: Approve an idea with a brand profile
- **WHEN** an admin approves a scored idea in a workspace with a brand profile
- **THEN** the idea is approved and its brief exists
- **Tests:** `tests/test_m16_02_runs_crawl_gate1.py::test_studio_approval_creates_brief`

### Requirement: Studio Connected Apps without secret leakage
Studio SHALL list connected apps with `secret_set` booleans and SHALL NOT return secret values or masks; admins SHALL save an app, apply a stack preset, and test a connection through admin-tier services (`F05`, `ADR-031`).

#### Scenario: Admin saves an API key
- **WHEN** an admin saves an LLM app with an API key and an editor lists the apps
- **THEN** the list shows `secret_set: {api_key: true}` and no response contains the key or a mask
- **Tests:** `tests/test_m16_02_connected_apps_api.py::test_connected_apps_never_return_secrets`, `tests/test_m16_01_admin_api.py::test_admin_routes_refuse_editor_and_viewer`, `web/src/__tests__/ConnectedApps.test.tsx`

#### Scenario: Presets and Test Connection
- **WHEN** an admin applies `pocket_free`, tests the extractor, applies `local_ollama`, and tests the LLM
- **THEN** the apps match the preset, the extractor test returns `ok: true`, the LLM test returns `ok: false` with a plain message, and an unknown preset returns `400`
- **Tests:** `tests/test_m16_02_connected_apps_api.py::test_presets_apply_and_test_connection_reports_status`, `web/src/__tests__/ConnectedApps.test.tsx`

### Requirement: Studio Webhooks
Studio SHALL let an admin add a webhook with chosen events (signing secret shown once), delete it, and resend a delivery, and SHALL show every member the webhooks and the delivery log without the signing secret (`F06`).

#### Scenario: Admin adds, resends, and deletes a webhook
- **WHEN** an admin adds a webhook for `topic.decided`, an event fires, and the admin resends its delivery and then deletes the webhook
- **THEN** the secret shows only in the create response, the delivery log lists the event, the resend is delivered, and the list is empty after the delete
- **Tests:** `tests/test_m16_02_webhooks_api.py::test_webhooks_create_list_resend_and_delete`, `tests/test_m16_01_admin_api.py::test_admin_routes_refuse_editor_and_viewer`, `web/src/__tests__/Webhooks.test.tsx`

### Requirement: Studio join page with H1-01 rules
Studio SHALL redeem a `?invite=` link on a join page that shows the workspace, email, and role; a new account SHALL set a password or use Google with the invited email, and an existing account SHALL authenticate (session or password) before it joins (`ADR-037`, `H1-01`).

#### Scenario: New invitee sets a password
- **WHEN** a signed-out invitee with no account opens the link and joins without a password, then with a password
- **THEN** the first try returns `400` and the invite stays pending; the second creates the account, opens a session, and a reused link returns `400`
- **Tests:** `tests/test_m16_02_join_api.py::test_join_creates_account_with_password_and_signs_in`, `web/src/__tests__/Join.test.tsx`

#### Scenario: Existing account must authenticate
- **WHEN** another signed-in user, then a signed-out caller with a wrong password, tries to redeem an invite for an existing account
- **THEN** both get `403` and no membership is made; the invitee signed in as that email joins with the invited role
- **Tests:** `tests/test_m16_02_join_api.py::test_join_existing_account_must_authenticate`, `web/src/__tests__/Join.test.tsx`

#### Scenario: Google sign-in for the invited email
- **WHEN** an invitee with no account selects **Continue with Google** and Google verifies the invited email
- **THEN** Studio creates the account, adds the membership, and opens a session
- **Tests:** `tests/test_m16_02_join_api.py::test_join_with_google_for_invited_email`

### Requirement: Studio first-boot Onboarding Wizard
While the database has zero workspaces, Studio SHALL show a 3-step wizard (Account → Features & apps → Website) that provisions the first admin, workspace, capabilities, and stack preset, optionally auto-seeds from the website, and signs the admin in; after setup the setup route SHALL refuse with `403` (`ADR-031`).

#### Scenario: Fresh boot through the wizard
- **WHEN** a person completes the wizard on an empty database with `pocket_free` and a website
- **THEN** the workspace exists with the chosen capabilities, the preset apps, and a seeded brand; the person is signed in as admin; setup is no longer needed and a second setup returns `403`
- **Tests:** `tests/test_m16_02_onboarding_api.py::test_first_boot_wizard_sets_up_workspace_and_signs_in`, `web/src/__tests__/OnboardingWizard.test.tsx`

#### Scenario: Password required
- **WHEN** the wizard posts an empty password
- **THEN** setup is refused and stays needed; a later setup whose website cannot be read still finishes and reports `seed_error`
- **Tests:** `tests/test_m16_02_onboarding_api.py::test_first_boot_wizard_needs_a_password`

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
