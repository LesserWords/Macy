# admin-ui Delta Specification

## ADDED Requirements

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

## MODIFIED Requirements

### Requirement: Draft Studio reading mode with decision bar and inspector
`web/` SHALL open a draft in reading mode (title, search description, and Markdown body with numbered source markers) and SHALL keep a sticky decision bar with status, quality score, sourced facts, reading time, **Approve**, **Approve & next**, and **Publish**. **Edit text** SHALL show the fields without YAML frontmatter. The inspector SHALL have **Fact Check** (source badge per claim) and **Quality Checklist** (plain-language items with **Ask AI to Fix**, which opens Send to AI with `apply_findings`) (`ADR-036`, `M17-01`).

#### Scenario: Draft opens for reading, not editing
- **WHEN** a member opens a draft
- **THEN** Studio shows the rendered article and no form fields; lists, emphasis, and `http`/`https` links render; `javascript:` links render as text; a claim found in the body gets a numbered marker tied to its source; **Edit text** shows the fields and **Save changes** sends only changed fields
- **Tests:** `web/src/__tests__/DraftStudio.test.tsx`, `web/src/__tests__/UsabilityPolish.test.tsx`, `tests/e2e/test_marketing_studio_e2e.py::test_j_studio_team_editor_and_solo_pocket`

#### Scenario: Decisions stay in reach
- **WHEN** a draft is ready for review
- **THEN** **Approve** and **Publish** stay in the sticky decision bar, **Approve & next** opens the next draft waiting for review, **Ask AI to fix all** opens Send to AI with every finding, and **Publish** asks for confirmation in a modal dialog that `Escape` closes
- **Tests:** `web/src/__tests__/DraftStudio.test.tsx`, `web/src/__tests__/UsabilityPolish.test.tsx`, `tests/e2e/test_marketing_studio_e2e.py::test_j_studio_reader_desk_journey`

## REMOVED Requirements

### Requirement: Draft Studio API routes
**Reason:** `POST /drafts/{id}/fix` is removed; AI corrections move to `/ai-actions` proposals (`ADR-047`).
**Migration:** replaced by **Draft Studio routes after Send to AI** in this change, with the same tests retargeted in S4.
