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
`web/` SHALL open a draft in reading mode (title, search description, Markdown body with numbered source markers) with a sticky decision bar (status, quality score, sourced facts, reading time, **Approve**, **Approve & next**, **Publish**). **Edit text** SHALL show the fields without YAML frontmatter. The inspector SHALL have **Fact Check** (source badge per claim) and **Quality Checklist** (plain-language items; **Ask AI to Fix** opens Send to AI with `apply_findings`) (`ADR-036`, `M17-01`).

#### Scenario: Draft opens for reading, not editing
- **WHEN** a member opens a draft
- **THEN** Studio shows the rendered article and no form fields; lists, emphasis, and `http`/`https` links render; `javascript:` links render as text; a claim found in the body gets a numbered marker tied to its source; **Edit text** shows the fields and **Save changes** sends only changed fields
- **Tests:** `web/src/__tests__/DraftStudio.test.tsx`, `web/src/__tests__/UsabilityPolish.test.tsx`, `tests/e2e/test_marketing_studio_e2e.py::test_j_studio_team_editor_and_solo_pocket`

#### Scenario: Decisions stay in reach
- **WHEN** a draft is ready for review
- **THEN** **Approve** and **Publish** stay in the sticky decision bar, **Approve & next** opens the next draft waiting for review, **Ask AI to fix all** opens Send to AI with every finding, and **Publish** asks for confirmation in a modal dialog that `Escape` closes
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

#### Scenario: Docker or LAN AI address sets free_local
- **WHEN** a person picks `local_ollama` and enters a non-loopback address (or none) and ticks **Free on a private (LAN) address**
- **THEN** setup stores `free_local = true` in the `llm` settings and Connected apps **Test** is OK; the box is hidden for a loopback address and `free_local` is stored as `false` when it is not sent
- **Tests:** `tests/test_m16_02_onboarding_api.py::test_setup_stores_free_local_only_when_sent`, `tests/e2e/test_j_pocket_onboarding.py::test_j_pocket_wizard_free_local_makes_docker_host_test_ok`, `web/src/__tests__/OnboardingWizard.test.tsx`

#### Scenario: Presets whose LLM does not take free_local ignore it
- **WHEN** setup posts `free_local = true` with a preset whose LLM plugin is not `ollama` or `openai_compat` (for example `pro_cloud`)
- **THEN** setup succeeds and `free_local` is not stored in the `llm` settings; a preset with an `ollama` or `openai_compat` LLM keeps it (#197)
- **Tests:** `tests/test_m16_02_onboarding_api.py::test_setup_ignores_free_local_without_a_local_llm`, `tests/test_m16_02_onboarding_api.py::test_setup_keeps_free_local_for_any_preset_with_a_local_llm`, `tests/test_m16_02_onboarding_api.py::test_setup_reads_the_preset_name_as_presets_do`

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

### Requirement: Draft Studio panel stays in view
`web/` SHALL keep the Draft Studio panel inside the viewport with its own scroll region on wide screens, and SHALL show it as a drawer dialog on narrow screens (`M18-06`, `ADR-048`).

#### Scenario: Panel scrolls on its own
- **WHEN** a member opens a draft with 20 findings on a 1440 × 900 screen
- **THEN** the panel stays visible beside the text and scrolls without moving the text
- **Tests:** `web/src/__tests__/DraftStudioLayout.test.tsx`, `tests/e2e/test_marketing_studio_e2e.py::test_j_studio_m18_06_reading_layout`

#### Scenario: Drawer on a phone
- **WHEN** a member opens a draft on a 390 px wide screen and chooses **Notes (n)**
- **THEN** the panel opens as a modal drawer that `Escape` closes
- **Tests:** `web/src/__tests__/DraftStudioLayout.test.tsx`, `tests/e2e/test_marketing_studio_e2e.py::test_j_studio_m18_06_reading_layout`

### Requirement: Findings, claims and image slots link to their passage
Every finding, claim and image slot SHALL carry one passage anchor (`quote`, `marker` or `document`). Choosing an item SHALL scroll to its passage and highlight it; choosing a marker in the text SHALL open its item. An item whose anchor no longer resolves SHALL stay listed and SHALL say that its passage is not found (`M18-06`, `ADR-048`).

#### Scenario: Finding and passage open each other
- **WHEN** a member chooses a review finding that quotes a sentence of the draft, and then chooses the marker on another sentence
- **THEN** the text scrolls to the quoted sentence and highlights it, and the second marker opens its own finding in the panel
- **Tests:** `web/src/__tests__/anchors.test.ts`, `web/src/__tests__/DraftStudioLayout.test.tsx`, `tests/e2e/test_marketing_studio_e2e.py::test_j_studio_m18_06_reading_layout`

#### Scenario: Edited passage is not found
- **WHEN** a member edits the quoted sentence away and saves
- **THEN** the finding stays in the panel, says **Not found in the text**, and has no scroll link
- **Tests:** `web/src/__tests__/anchors.test.ts`, `web/src/__tests__/DraftStudioLayout.test.tsx`, `tests/e2e/test_marketing_studio_e2e.py::test_j_studio_m18_06_reading_layout`

### Requirement: Send to AI shows target, prompt and cost before sending
`web/` SHALL offer one Send to AI dialog for every promptable action. The dialog SHALL let the member choose the target (`integrated`, `local`, `chat`), SHALL show the full prompt, the estimated cost in US$ with its basis or **unknown**, and the remaining monthly budget, and SHALL disable each target with a reason when it is not configured or not allowed for the member's role. Prompts SHALL use the campaign content locale; dialog text SHALL use the UI locale (`M18-06`, `ADR-047`).

#### Scenario: Owner compares targets before sending
- **WHEN** an editor opens Send to AI on a finding in a workspace with an `llm` integration and earlier `write` usage
- **THEN** the dialog shows the prompt, an estimate such as **≈ US$ 0.03 (from 14 earlier calls)**, the budget left this month, **Local AI** disabled with **Not set up**, and **Open chat** at US$ 0
- **Tests:** `web/src/__tests__/SendToAI.test.tsx`, `tests/test_m18_06_ai_actions.py::test_preview_estimate_from_ledger`

#### Scenario: Viewer can copy but not run
- **WHEN** a viewer opens Send to AI
- **THEN** **Copy prompt** works and the integrated and local targets and **Accept** are disabled with the reason
- **Tests:** `web/src/__tests__/SendToAI.test.tsx`, `tests/test_m18_06_ai_actions.py::test_viewer_preview_only`

### Requirement: AI draft results are proposals the member accepts
`web/` SHALL show every AI draft result as a diff against the saved draft. **Accept** SHALL save the result as an inline edit that returns the draft to `draft` status and needs a new check; **Discard** SHALL change nothing. A proposal SHALL NOT approve, decline, publish or create a draft revision (`M18-06`, `ADR-047`).

#### Scenario: Pasted chat result becomes an edit
- **WHEN** an editor copies the prompt to an open chat, pastes the returned Markdown, and chooses **Accept**
- **THEN** Studio shows the diff first, then saves title and body through `PATCH /drafts/{id}`, the status is `draft`, and the revision number is unchanged
- **Tests:** `web/src/__tests__/SendToAI.test.tsx`, `tests/test_m18_06_ai_actions_integrated.py::test_proposal_creates_no_revision`

#### Scenario: Accept does not overwrite another editor
- **WHEN** an editor runs an action, another editor saves a body edit, and the first editor chooses **Accept**
- **THEN** the save fails with a conflict because `base_body_sha256` no longer matches, the other edit stays, and Studio offers to run the action again
- **Tests:** `tests/test_m18_06_ai_actions_integrated.py::test_accept_refuses_changed_body`, `web/src/__tests__/SendToAI.test.tsx`

#### Scenario: Accepted edit records the action
- **WHEN** an editor accepts an integrated `apply_findings` result before S15
- **THEN** `draft.edited` carries `ai_action {kind: "apply_findings", target: "integrated"}` and the actor, marked as client metadata, with no `proposal_id`
- **Tests:** `tests/test_m18_06_ai_actions_integrated.py::test_accept_records_ai_action`

#### Scenario: No AI action on a decided draft
- **WHEN** an editor runs an integrated or local action on an `approved`, `evaluating`, `published` or `declined` draft
- **THEN** the action is refused before any LLM call, and no `usage_ledger` row is written
- **Tests:** `tests/test_m18_06_ai_actions_integrated.py::test_run_refuses_non_editable_draft`

### Requirement: Draft Studio shows image slots in place
`web/` SHALL show each image slot at its anchor (top for `hero`, its marker for `inline` and `diagram`, the **Images** tab for `social`) with purpose, prompt, alt text and aspect ratio, a **Copy prompt** button, and **Asset delivered** (Send to AI for the prompt is deferred to #211) with an `https` URL field for editors (`M18-06`, `ADR-048`).

#### Scenario: Editor delivers an asset
- **WHEN** an editor copies a `hero` prompt and later enters `https://cdn.example.com/hero.webp` under **Asset delivered**
- **THEN** the slot shows the delivered address as a link, the draft status stays as it was, and Gate 2 state is unchanged
- **Tests:** `web/src/__tests__/ImageSlots.test.tsx`, `tests/test_m18_06_image_api.py::test_asset_url_keeps_gate_state`

#### Scenario: Viewer cannot change an image slot
- **WHEN** a `viewer` calls `PUT /drafts/{id}/image-slots/{slot}` or `macy_set_image_asset`
- **THEN** both fail with `PERMISSION_DENIED`, and the slot and the draft are unchanged
- **Tests:** `tests/test_m18_06_image_api.py::test_viewer_cannot_change_image_slot`

### Requirement: Gate screens expose every decision option
`web/` SHALL offer brief options, a note and **Skip the rest** (reject the rest) at Gate 1, and **Decline** with a note, **Quick check (free)**, **Re-verify claims**, draft cost and publication state at Gate 2. Controls SHALL be disabled with a reason when the role cannot use them (`M18-06`).

#### Scenario: Owner approves one idea with a deep brief and rejects the rest
- **WHEN** the owner opens **Brief options and note** on one idea, chooses depth `deep` and **Approve with options**, then **Skip the rest** and confirms the count
- **THEN** the approval sends `brief_options.research_depth = "deep"`, and every other listed idea awaiting a decision **in the current run** is skipped through `bulk_reject_topics(run_id=…)`, with one event per idea that names the actor; ideas of other runs are unchanged
- **Tests:** `web/src/__tests__/ContentIdeas.test.tsx`, `tests/test_m18_06_gate1.py::test_approve_with_brief_options`, `tests/test_m18_06_gate1.py::test_reject_rest_scoped_to_run`, `tests/test_m18_06_gate1.py::test_reject_rest_refuses_other_workspace`, `tests/e2e/test_marketing_studio_e2e.py::test_j_studio_m18_06_gate1_options`

#### Scenario: Editor declines a draft with a note
- **WHEN** an editor chooses **Decline** and writes "angle is off-brand"
- **THEN** the draft is `declined` and the note is stored with the decision
- **Tests:** `tests/test_m18_06_gate2.py::test_decline_with_note`, `web/src/__tests__/DraftStudioGate2.test.tsx`

#### Scenario: Editor runs the free quick check and re-verifies claims
- **WHEN** an editor chooses **Quick check (free)** on an edited draft, then **Re-verify claims** on the Fact Check tab
- **THEN** the check runs only the deterministic checks with no LLM call (a pass moves the draft to Gate 2 with no rubric score; the human still decides), and the re-verify first shows the claim count and the average paid re-verify spend per draft from `usage_ledger` (or **Cost unknown**) before it runs
- **Tests:** `tests/test_m18_06_gate2.py::test_quick_check_is_deterministic_only`, `tests/test_m18_06_gate2.py::test_quick_check_makes_no_llm_call`, `tests/test_m18_06_gate2.py::test_verify_claims_preview_then_run`, `web/src/__tests__/DraftStudioGate2.test.tsx`, `tests/e2e/test_marketing_studio_e2e.py`

### Requirement: Setup screens expose research, run and inventory options
`web/` SHALL offer:
- a brief panel (view, regenerate at a depth, revise, write);
- Campaign research settings with a live monthly estimate;
- **Run now** options and **Re-run stage**;
- published inventory with sitemap import;
- draft import and adaptation;
- **Check all** on Sources, SEO **Advanced** options (external links, max pages), every brand field, and a draft or live choice when publishing.

Controls SHALL be disabled with a reason when the role cannot use them (`M18-06`).

#### Scenario: Editor regenerates a brief deep and writes a draft
- **WHEN** an editor opens the **Brief** tab of Draft Studio, chooses depth `deep` and **Regenerate**, and confirms **Create new version**
- **THEN** the preview first shows the estimate and that search costs are not included, the run adds brief version 2 and keeps version 1, and **Write draft** then uses version 2; a viewer reads the brief with every control disabled and the reason on screen
- **Tests:** `tests/test_m18_06_brief.py::test_m18_06_brief_regenerate_adds_version`, `tests/test_m18_06_brief.py::test_m18_06_brief_only_the_latest_version_runs`, `web/src/__tests__/BriefPanel.test.tsx`, `tests/e2e/test_marketing_studio_e2e.py::test_j_studio_m18_06_brief_panel`

#### Scenario: Admin checks all sources
- **WHEN** an admin chooses **Check all** on Sources, with one source switched off and no news search app connected in a live environment
- **THEN** Studio lists one result per source: the switched-off source is not fetched, and each site-search source says no news search app is connected; the server never falls back to an environment search key, refuses at the monthly cap before every paid search call (and when the workspace has no cap), and marks sources it has no time left for as timed out
- **Tests:** `tests/test_m18_06_misc.py::test_check_all_sources_reports_every_listed_source`, `tests/test_m18_06_misc.py::test_check_all_without_search_app_reports_error`, `tests/test_m18_06_misc.py::test_check_all_checks_the_cap_before_each_paid_search`, `tests/test_m18_06_misc.py::test_check_all_refuses_paid_search_without_a_monthly_cap`, `web/src/__tests__/SourcesSettings.test.tsx`

#### Scenario: Editor publishes live from the confirm dialog
- **WHEN** an approver picks **Live (public)** in the Publish dialog
- **THEN** `POST /drafts/{id}/publish` sends `mode=live` to `publish_draft`; `scheduled`, unknown modes and any `destination` field are refused with a validation error; staging still forces `draft`; a viewer or an unapproved draft is refused; changing a published article's mode records `publication.mode_changed` with the actor
- **Tests:** `tests/test_m18_06_misc.py::test_publish_route_passes_mode_only`, `tests/test_m18_06_misc.py::test_publish_draft_then_live_records_who_took_it_public`, `tests/test_m18_06_misc.py::test_publish_route_refuses_unapproved_and_staging_forces_draft`, `tests/test_m18_06_misc.py::test_publish_route_refuses_a_viewer`, `web/src/__tests__/DraftStudio.test.tsx`

#### Scenario: Campaign shows the monthly estimate
- **WHEN** an admin sets 3 articles per week, 20 candidate themes and depth `deep`
- **THEN** the form shows the value of `estimate_monthly_cost(3, candidate_themes_count=20, research_depth="deep", image_briefs=True)`
- **Tests:** `web/src/__tests__/CampaignBrandSettings.test.tsx`, `tests/test_m18_06_campaign.py::test_estimate_route_matches_service`

#### Scenario: Admin imports the published sitemap
- **WHEN** an admin imports `https://blog.example.com/sitemap.xml`
- **THEN** Published posts shows the inserted, updated and total counts, and those URLs no longer come back as Gate 1 ideas
- **Tests:** `tests/test_m18_06_sitemap.py::test_import_sitemap_route_admin_only`, `tests/test_m18_06_sitemap.py::test_list_publications_is_workspace_scoped`, `tests/test_inventory.py::test_already_covered_check_ac4`, `web/src/__tests__/PublishedPosts.test.tsx`

#### Scenario: Private sitemap address refused
- **WHEN** an admin imports `http://169.254.169.254/sitemap.xml` or `http://10.0.0.5/sitemap.xml`
- **THEN** the route refuses with a validation error before any fetch; it always calls `import_sitemap` with `is_production=True` and never forwards a client value
- **Tests:** `tests/test_m18_06_sitemap.py::test_import_sitemap_refuses_private_address`

#### Scenario: Roles for run options and re-run
- **WHEN** a `viewer` starts a run with options or re-runs a stage, and an `editor` imports a sitemap
- **THEN** each call fails with `PERMISSION_DENIED` and changes nothing; `editor` and above may start runs with options and re-run a stage; only `owner` and `admin` import a sitemap
- **Tests:** `tests/test_m18_06_runs.py::test_run_roles`, `tests/test_m18_06_sitemap.py::test_import_sitemap_route_admin_only`

#### Scenario: Run now with options
- **WHEN** an `editor` starts **Run now** with 12 ideas to find, depth `deep` and 14 days to look back
- **THEN** the run window is 14 days, the run cap stays the campaign value, and the worker reads the other options from the run's `run.config_snapshot` event; out-of-range options are refused before a run is created
- **Tests:** `tests/test_m18_06_runs.py::test_run_with_options_applied_by_worker`, `tests/test_m18_06_runs.py::test_run_options_bounded_at_service`

#### Scenario: Re-run one stage of a failed run
- **WHEN** an `editor` re-runs `score` or `research` on a failed or blocked run
- **THEN** the run is claimed once (a second click, or another active run in the campaign, gets `409`), the monthly and run caps are checked first, `score` scores the run's research again without collecting it, and `research` collects and then scores
- **Tests:** `tests/test_m18_06_runs.py::test_rerun_stage_resumes_failed_run`, `tests/test_m18_06_runs.py::test_rerun_stage_claims_run_once`, `tests/test_m18_06_runs.py::test_rerun_stage_refuses_while_campaign_has_active_run`, `tests/test_m18_06_runs.py::test_rerun_stage_respects_caps`

#### Scenario: Re-run never undoes a Gate 1 decision
- **WHEN** a run with an approved or rejected idea is later blocked (for example on the run cap during a brief) and an `editor` re-runs `score`, or re-runs a run that is not the campaign's latest
- **THEN** the call fails with a validation error and changes nothing; scoring a decided idea again keeps its status, `decided_by`, `decided_at` and note (`ADR-013`)
- **Tests:** `tests/test_m18_06_runs.py::test_rerun_stage_keeps_gate1_decisions`, `tests/test_m18_06_runs.py::test_rescoring_keeps_decided_opportunities`, `tests/test_m18_06_runs.py::test_rerun_stage_refuses_older_run`

#### Scenario: Re-run a blocked run
- **WHEN** an `editor` re-runs a run blocked on `cap_reached`, or on `integration_missing`
- **THEN** a capped run resumes only while its spend is strictly below the run cap (at the cap the call fails with `BUDGET_CAP_EXCEEDED` and the run stays blocked), and a run blocked on a missing integration runs again
- **Tests:** `tests/test_m18_06_runs.py::test_rerun_capped_run_resumes_only_below_cap`, `tests/test_m18_06_runs.py::test_rerun_run_blocked_on_missing_integration`

#### Scenario: Editor imports a draft for Gate 2
- **WHEN** an `editor` pastes Markdown in Drafts › **Import draft** with the default options
- **THEN** the draft enters Gate 2 with a gate verdict (`pass`, `revision` or `reject`), never `approved`; no LLM call is made, and the server reads no file named in the request
- **Tests:** `tests/test_m18_06_import.py::test_m18_06_import_draft_enters_gate2_as_a_draft`, `web/src/__tests__/ImportDraft.test.tsx`, `tests/e2e/test_marketing_studio_e2e.py::test_j_studio_m18_06_import_draft`

#### Scenario: Draft import refuses bad requests before any write
- **WHEN** a `viewer` imports, a member names another workspace or another workspace's brief, the body is over 200,000 characters, the format is not `blog-short`, `blog` or `blog-long`, or `adapt` comes with a `brief_id`
- **THEN** the call fails (`403`, `400` or `422`) and creates no draft
- **Tests:** `tests/test_m18_06_import.py::test_m18_06_import_viewer_is_denied`, `tests/test_m18_06_import.py::test_m18_06_import_is_tenant_scoped_and_size_limited`, `tests/test_m18_06_import.py::test_m18_06_import_refuses_bad_options_before_any_write`

#### Scenario: Paid draft import checks the caps first
- **WHEN** `adapt` is on, or `deterministic_only` is `false`, and the monthly cap (or, with a `brief_id`, that brief's run cap) is reached
- **THEN** the call fails with `402 BUDGET_CAP_EXCEEDED` before any draft or spend is written; a run over its cap is marked `blocked` with a `budget.cap_reached` event (F17 AC2). The CLI and MCP import and adapt share these services, so they refuse at the cap too
- **Tests:** `tests/test_m18_06_import.py::test_m18_06_import_paid_paths_check_the_monthly_cap_first`, `tests/test_m18_06_import.py::test_m18_06_import_llm_judge_checks_the_brief_run_cap_first`, `tests/test_m18_06_import.py::test_m18_06_import_adapt_maps_to_adapt_service`

### Requirement: Draft Studio routes after Send to AI
`engine/api` SHALL serve `GET`/`PATCH /api/v1/drafts/{id}` and `POST /api/v1/drafts/{id}/check`, `/publish`, each calling one `engine.services` function. `POST /drafts/{id}/fix` is removed; AI corrections use `/ai-actions` (`ADR-036`, `M17-01`, `ADR-047`).

#### Scenario: Draft routes read, edit, check, and publish through services
- **WHEN** a signed-in `editor` opens, edits, checks, and publishes a draft through `/api/v1/drafts/{id}`
- **THEN** each route returns the service result, writes need the CSRF header, the read view holds no YAML frontmatter, and `POST /drafts/{id}/fix` returns `404`
- **Tests:** `tests/test_m15_03_draft_studio_api.py::test_draft_studio_routes_roundtrip`

#### Scenario: Viewer cannot change a draft
- **WHEN** a `viewer` calls edit, check, publish, or an integrated AI action
- **THEN** the API returns `403` `PERMISSION_DENIED` and the draft does not change
- **Tests:** `tests/test_m15_03_draft_studio_api.py::test_viewer_cannot_change_draft`

#### Scenario: Budget errors show as plain language
- **WHEN** an integrated AI action or a check stops on a budget cap
- **THEN** the API returns `402` `BUDGET_CAP_EXCEEDED` with a recovery hint and no stack trace
- **Tests:** `tests/test_m15_03_draft_studio_api.py::test_budget_cap_is_plain_language`, `web/src/__tests__/DraftStudio.test.tsx`

### Requirement: Studio inbox for open-chat proposals
`web/` SHALL list the pending proposals of a draft above its text, each with its note and a diff against the saved text. **Accept** SHALL apply it once; a proposal made on an older text SHALL show **Based on an older version** and offer **Accept anyway** instead; **Discard** SHALL change nothing. For a `viewer` both buttons SHALL be disabled with the reason (`M18-06`, `ADR-047`).

#### Scenario: Editor accepts or discards
- **WHEN** an editor opens a draft with one current and one stale proposal, discards the first and chooses **Accept anyway** on the second
- **THEN** the first disappears without a change, the second is saved as an edit, the draft returns to `draft`, and the inbox is empty
- **Tests:** `tests/e2e/test_marketing_studio_e2e.py::test_j_studio_m18_06_ai_proposals_inbox`, `tests/test_m18_06_ai_proposals.py::test_studio_inbox_routes`

#### Scenario: Viewer reads but cannot decide
- **WHEN** a `viewer` opens the inbox
- **THEN** the list loads and **Accept** and **Discard** are disabled with the reason; the API refuses with `PERMISSION_DENIED`
- **Tests:** `web/src/__tests__/ProposalsInbox.test.tsx`, `tests/test_m18_06_ai_proposals.py::test_viewer_cannot_discard`

### Requirement: Studio keeps screen and unsaved work
`web/` SHALL give each screen and each settings panel its own path, SHALL restore the screen from the path on load and on Back, and SHALL keep unsaved Campaign changes when the user changes screen. `engine/api` SHALL serve `index.html` for an unknown path that has no file extension and is outside `/api/` (`M18-03`).

#### Scenario: Reload keeps the screen
- **WHEN** a member opens `/configuracoes/fontes` directly or reloads it
- **THEN** the API returns `index.html` and Studio shows Settings with the Sources panel open
- **Tests:** `tests/test_m18_03_spa_fallback.py::test_screen_paths_serve_the_studio_but_api_and_files_still_404`, `tests/e2e/test_marketing_studio_e2e.py::test_j_studio_m18_03_ux_review_fixes`, `web/src/__tests__/Routes.test.ts`

#### Scenario: Unknown API path stays an API error
- **WHEN** a client requests an unknown `/api/` path
- **THEN** the API returns `404` and not `index.html`
- **Tests:** `tests/test_m18_03_spa_fallback.py::test_screen_paths_serve_the_studio_but_api_and_files_still_404`

#### Scenario: Campaign changes survive a tab change
- **WHEN** an admin ticks a day in Campaign, opens another screen, and comes back
- **THEN** the day stays ticked and the form shows **Unsaved changes** until Save
- **Tests:** `tests/e2e/test_marketing_studio_e2e.py::test_j_studio_m18_03_ux_review_fixes`, `web/src/__tests__/CampaignBrandSettings.test.tsx`

### Requirement: Studio shows readiness and true app status
`web/` SHALL show a readiness checklist (sources, brand voice, apps, run) on Home with the per-run cap next to the run button. Connected Apps SHALL count verified apps, SHALL show each app state as a word, an icon, and a colour with the last test time, and SHALL offer **Test all** (`M18-03`).

#### Scenario: Home shows what is missing before a run
- **WHEN** a workspace has no sources and no brand voice
- **THEN** Home marks both steps as not done with a link to each panel and shows the per-run cap
- **Tests:** `tests/e2e/test_marketing_studio_e2e.py::test_j_studio_m18_03_ux_review_fixes`, `web/src/__tests__/Home.test.tsx`

#### Scenario: App status does not contradict itself
- **WHEN** one of six apps passed its last test and five are not tested
- **THEN** the Settings tile says **1 of 6 verified** and each app shows its own state and last test time
- **Tests:** `tests/e2e/test_marketing_studio_e2e.py::test_j_studio_m18_03_ux_review_fixes`, `web/src/__tests__/ConnectedApps.test.tsx`

### Requirement: Studio is visually and verbally consistent
`web/` SHALL use one primary button style, one content width, and one title size on every screen; SHALL show pointer cursors on enabled buttons; SHALL translate plugin field titles and options; SHALL avoid `Gate 1` and `RBAC` in UI text; and SHALL set `<html lang>` to the UI language (`M18-03`).

#### Scenario: Language attribute follows the UI
- **WHEN** the user switches the UI to `pt-BR`
- **THEN** `document.documentElement.lang` is `pt-BR`
- **Tests:** `tests/e2e/test_marketing_studio_e2e.py::test_j_studio_m18_03_ux_review_fixes`, `web/src/__tests__/i18n.test.ts`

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

### Requirement: Approving a Quick-check-only draft asks for confirmation
`web/` SHALL ask for one explicit confirmation before it sends the approval of a Gate 2 draft that has no rubric score (it passed only the free Quick check), from **Approve** and from **Approve & next**. The dialog SHALL say that the draft has no AI review. A scored draft SHALL keep the one-click approval.

#### Scenario: Editor approves a Quick-check-only draft
- **WHEN** an editor chooses **Approve** or **Approve & next** on a draft with no rubric score
- **THEN** a dialog **Approve without AI review?** opens and nothing is sent; **Approve anyway** sends the approval once, **Cancel** sends nothing
- **Tests:** `tests/e2e/test_marketing_studio_e2e.py::test_j_studio_quick_check_approve_asks_first`, `web/src/__tests__/DraftStudioGate2.test.tsx`
