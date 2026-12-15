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
- **Tests:** `web/src/__tests__/DraftStudioLayout.test.tsx`

### Requirement: Findings, claims and image slots link to their passage
Every finding, claim and image slot SHALL carry one passage anchor (`quote`, `marker` or `document`). Choosing an item SHALL scroll to its passage and highlight it; choosing a marker in the text SHALL open its item. An item whose anchor no longer resolves SHALL stay listed and SHALL say that its passage is not found (`M18-06`, `ADR-048`).

#### Scenario: Finding and passage open each other
- **WHEN** a member chooses a review finding that quotes a sentence of the draft, and then chooses the marker on another sentence
- **THEN** the text scrolls to the quoted sentence and highlights it, and the second marker opens its own finding in the panel
- **Tests:** `web/src/__tests__/anchors.test.ts`, `web/src/__tests__/DraftStudioLayout.test.tsx`

#### Scenario: Edited passage is not found
- **WHEN** a member edits the quoted sentence away and saves
- **THEN** the finding stays in the panel, says **Not found in the text**, and has no scroll link
- **Tests:** `web/src/__tests__/anchors.test.ts`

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

### Requirement: Draft Studio shows image slots in place
`web/` SHALL show each image slot at its anchor (top for `hero`, its marker for `inline` and `diagram`, the **Images** tab for `social`) with purpose, prompt, alt text and aspect ratio, a **Copy prompt** button, Send to AI for the prompt, and **Asset delivered** with an `https` URL field for editors (`M18-06`, `ADR-048`).

#### Scenario: Editor delivers an asset
- **WHEN** an editor copies a `hero` prompt and later enters `https://cdn.example.com/hero.webp` under **Asset delivered**
- **THEN** the slot shows the image, the draft status stays as it was, and Gate 2 state is unchanged
- **Tests:** `web/src/__tests__/ImageSlots.test.tsx`, `tests/test_m18_06_image_api.py::test_asset_url_keeps_gate_state`

### Requirement: Gate screens expose every decision option
`web/` SHALL offer brief options, a note and **Reject the rest** at Gate 1, and **Decline** with a note, **Quick check (free)**, **Re-verify claims**, draft cost and publication state at Gate 2. Controls SHALL be disabled with a reason when the role cannot use them (`M18-06`).

#### Scenario: Owner approves one idea with a deep brief and rejects the rest
- **WHEN** the owner chooses **Approve ▾** with depth `deep` on one idea, then **Reject the rest** and confirms the count
- **THEN** the approval sends `brief_options.research_depth = "deep"`, and every other idea awaiting a decision is skipped
- **Tests:** `web/src/__tests__/ContentIdeas.test.tsx`, `tests/test_m18_06_gate1.py::test_approve_with_brief_options`

#### Scenario: Editor declines a draft with a note
- **WHEN** an editor chooses **Decline** and writes "angle is off-brand"
- **THEN** the draft is `declined` and the note is stored with the decision
- **Tests:** `tests/test_m18_06_gate2.py::test_decline_with_note`

### Requirement: Setup screens expose research, run and inventory options
`web/` SHALL offer:
- a brief panel (view, regenerate at a depth, revise, write);
- Campaign research settings with a live monthly estimate;
- **Run now** options and **Re-run stage**;
- published inventory with sitemap import;
- draft import and adaptation.

Controls SHALL be disabled with a reason when the role cannot use them (`M18-06`).

#### Scenario: Campaign shows the monthly estimate
- **WHEN** an admin sets 3 articles per week, 20 candidate themes and depth `deep`
- **THEN** the form shows the value of `estimate_monthly_cost(3, candidate_themes_count=20, research_depth="deep")`
- **Tests:** `web/src/__tests__/CampaignBrandSettings.test.tsx`, `tests/test_m18_06_campaign.py::test_estimate_route_matches_service`

#### Scenario: Admin imports the published sitemap
- **WHEN** an admin imports `https://blog.example.com/sitemap.xml`
- **THEN** Published posts shows the inserted, updated and total counts, and those URLs no longer come back as Gate 1 ideas
- **Tests:** `tests/test_m18_06_sitemap.py::test_import_sitemap_route_admin_only`
