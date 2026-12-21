# writing Specification

## Purpose
Drafts authoritative articles in the campaign locale and brand voice, tracing every factual claim to verified sources.

## Requirements

### Requirement: Article generation with claim provenance
The system SHALL generate article drafts (`ContentDraft`) from an `EditorialBrief` in the campaign's locale and pinned brand voice, persist each claim in `draft_claims` with database-enforced `document_id` provenance for all `fact` claims, support revisions `0` through `2` incorporating evaluator findings, and record LLM usage in `usage_ledger` with stage `write` and `prompt_version`.

#### Scenario: Draft creation at revision 0 from editorial brief
- **WHEN** `production.write(brief)` is called for a finalized brief
- **THEN** a draft at `revision = 0` is persisted in `drafts` with `status = 'draft'`, its `payload` validates against `ContentDraft`, and `usage_ledger` records a row with `stage = 'write'` and the `write_blog.md` `prompt_version`

#### Scenario: Draft claims enforce factual provenance
- **WHEN** an article draft is written and persisted
- **THEN** every claim in `ContentDraft.claims` is stored in `draft_claims` ordered by `idx`, every `fact` claim references an existing workspace `documents.id`, and any `fact` claim with `document_id IS NULL` or a cross-tenant `document_id` is rejected by the database (`SQLSTATE 23514` / `23503`)

#### Scenario: Revision counter capped at two attempts
- **WHEN** `production.write(brief, findings)` is called for a revision after quality evaluation
- **THEN** the evaluator's findings are included in the writer input, a new draft row with `revision + 1` is persisted up to `revision = 2`, and attempting `revision = 3` is rejected by the database `CHECK (revision BETWEEN 0 AND 2)` constraint (`SQLSTATE 23514`)

### Requirement: External Markdown/PDF and agent-authored draft import with format sizing
The system SHALL support importing ready-made `.md` (`python-frontmatter`) and `.pdf` (`pymupdf4llm`) files or structured `ContentDraft` payloads (`services.import_external_draft`, `extract_file_to_markdown`, and `parse_markdown_draft`) pinned to a selected `FormatPack` (`blog-short`, `blog`, or `blog-long`), bootstrapping an ad-hoc `EditorialBrief` when `brief_id` is omitted and appending revisions `0..2` when `brief_id` is provided (`F12`, `F13`, `F21 AC11`, `ADR-025`).

#### Scenario: Parsing raw Markdown with YAML frontmatter or PDF into a valid ContentDraft payload
- **WHEN** `extract_file_to_markdown` and `parse_markdown_draft` receive a `.pdf` or `.md` file containing H1/H2 sections, optional YAML frontmatter (`title`, `slug`, `meta_description`, `primary_keyword`, `format_slug`), and optional FAQ/CTA blocks
- **THEN** `pymupdf4llm` and `python-frontmatter` extract and normalize a valid `ContentDraft` payload with kebab-case `slug`, bounded `meta_description` (`110..160` characters), structured `faq` and `cta`, and `claims` linked to supplied `document_id`s

#### Scenario: Importing draft revisions respects the two-revision cap
- **WHEN** `services.import_external_draft` is called repeatedly for the same `brief_id`
- **THEN** revisions `0`, `1`, and `2` are persisted in `drafts` with `draft_claims`, and attempting a fourth import (`revision = 3`) is rejected cleanly

### Requirement: Pass-by-value cross-workspace brand and persona adaptation
The system SHALL provide a pass-by-value `adapt_brand` rewrite mode (`engine/production/rewrite.py`, `prompts/rewrite_draft.md`), zero-DB stateless helper (`services.adapt_draft_stateless`), and tenant-isolated workspace adapter (`services.adapt_draft_for_workspace`) so an article authored for one brand or workspace can be adapted to another brand's `BrandProfile` and `IndustryPack` without cross-workspace database foreign keys (`ADR-034`, `M11-02`).

#### Scenario: Workspace adaptation re-ingests cited URLs into target tenant without cross-tenant FKs
- **WHEN** `services.adapt_draft_for_workspace` receives a source Markdown draft by value plus target `workspace_id`, `user_id`, and optional source documents/URLs
- **THEN** cited public URLs are ingested into the target workspace's own `documents` table, `claims` are rebound to target-workspace document IDs, `rewrite_draft(mode="adapt_brand")` produces a persona-adapted draft, and the draft is evaluated and queued at Gate 2 inside the target workspace

#### Scenario: Stateless brand adaptation transforms draft without database access
- **WHEN** `services.adapt_draft_stateless` runs with a Markdown file or string, resolved `BrandProfile` fixture, and `IndustryPack`
- **THEN** it produces an adapted Markdown draft, compliance verdict, and anti-cannibalization uniqueness metrics with zero PostgreSQL connection

### Requirement: AI actions assemble one prompt and return proposals
`engine.services` SHALL assemble each promptable draft action once, as the stage template plus a JSON input built from the saved draft, its claims, the chosen findings or passage, the instructions, the brief summary and the brand rules. All targets SHALL use this assembly. Draft actions SHALL return a proposal and SHALL NOT create a revision or change draft status (`M18-06`, `ADR-047`).

#### Scenario: Chat prompt equals the server prompt
- **WHEN** an editor previews `change_request` with the instruction "shorter intro" on a passage
- **THEN** the preview text equals the template, a blank line, `Input:` and the JSON input that the integrated target sends, and the input holds the passage quote and the saved body
- **Tests:** `tests/test_m18_06_ai_actions.py::test_chat_prompt_matches_server_assembly`

#### Scenario: Proposal keeps manual edits
- **WHEN** an editor saved a manual edit and then runs `apply_findings` with the integrated target
- **THEN** the input body is the saved edited body, and the draft revision and status are unchanged until the editor accepts
- **Tests:** `tests/test_m18_06_ai_actions_integrated.py::test_proposal_uses_saved_body`

### Requirement: Drafts carry image slots from the brief
`EditorialBrief` SHALL accept optional `image_ideas`, and `ContentDraft` SHALL accept optional `image_slots` (fields in `ADR-048`). When `config.image_briefs` is true, the writer SHALL return slots within the format pack limits and one `<!-- macy:image <id> -->` marker per `inline` or `diagram` slot. Revisions and rewrites SHALL keep slots and markers (`M18-06`, `ADR-048`).

#### Scenario: Writer returns slots for a blog draft
- **WHEN** the fake LLM writes a `blog` draft with `image_briefs` true
- **THEN** the draft has 2–4 slots, one `hero`, and one marker in `body_md` per `inline` slot
- **Tests:** `tests/test_m18_06_image_checks.py::test_writer_returns_slots_within_pack`

#### Scenario: Image briefs off
- **WHEN** `config.image_briefs` is false
- **THEN** the brief has no `image_ideas` and the draft has no `image_slots`
- **Tests:** `tests/test_m18_06_image_checks.py::test_image_briefs_off`

### Requirement: Image slot changes are guarded and audited
Image slots SHALL change only through `services.update_image_slot` (REST, MCP, CLI), never `PATCH /drafts/{id}`, on the latest revision, with `WHERE status = <status read>` and an event naming the actor. `asset_url` alone SHALL be allowed in `EDITABLE_DRAFT_STATUSES` and `approved` and keep the status. `alt_text` or `prompt` SHALL follow `update_draft_payload`: editable statuses only, status back to `draft`. Other cases SHALL be refused (`M18-06`, `ADR-048`).

#### Scenario: Asset on an approved draft
- **WHEN** an editor sets `asset_url` on a slot of an `approved` draft
- **THEN** the status stays `approved`, and one `draft.image_asset_set` event names the editor and the slot
- **Tests:** `tests/test_m18_06_image_api.py::test_asset_url_keeps_gate_state`

#### Scenario: Text edit follows the inline-edit rules
- **WHEN** an editor changes `alt_text` on a `pass` draft, and then on an `approved` draft
- **THEN** the first saves and returns the draft to `draft`; the second is refused and nothing changes
- **Tests:** `tests/test_m18_06_image_api.py::test_slot_text_follows_edit_rules`

#### Scenario: Refused states
- **WHEN** the draft is `evaluating`, `published` or `declined`, the slot is on an older revision, or the status changes between the read and the update
- **THEN** the call fails with a conflict, and the slot is unchanged
- **Tests:** `tests/test_m18_06_image_api.py::test_slot_update_guarded_by_status`

#### Scenario: Slot change and body edit at the same time
- **WHEN** one editor sets a slot's `asset_url` while another saves a body edit on the same draft revision
- **THEN** after both commit, the payload has the new asset URL and the new body; neither write overwrote the other
- **Tests:** `tests/test_m18_06_image_api.py::test_slot_and_body_edits_both_survive`

#### Scenario: Image prompt from AI is accepted as a slot edit
- **WHEN** an editor runs Send to AI with `image_prompt` on a slot of a `pass` draft and accepts the result
- **THEN** Studio saves it with `update_image_slot(prompt=…)`, the draft returns to `draft`, and the same action on an `approved` draft is refused
- **Tests:** `tests/test_m18_06_image_api.py::test_image_prompt_accept_uses_slot_rules` (the service rule; the Send to AI `image_prompt` kind and its Studio path are deferred to #211)

### Requirement: AI actions run and save on the latest revision only
`run_ai_action` SHALL refuse a draft that is not the latest revision of its brief before any LLM call. A save of an AI result whose guarded `UPDATE` matches no row SHALL fail with `DraftChanged` (`409 DRAFT_CHANGED`) and write nothing (#205).

#### Scenario: Older revision
- **WHEN** an editor runs an integrated AI action on an older revision whose status is still editable
- **THEN** the run is refused before any LLM call and no `usage_ledger` row is written
- **Slice:** S3
- **Tests:** `tests/test_m18_06_ai_actions_integrated.py::test_run_refuses_an_older_revision`

#### Scenario: Save between the read and the write
- **WHEN** another session saves the body after the edit reads the draft and before the guarded `UPDATE`
- **THEN** the edit fails with `DraftChanged` and the AI result is not saved
- **Slice:** S3
- **Tests:** `tests/test_m18_06_ai_actions_integrated.py::test_save_race_after_the_read_is_a_conflict`, `tests/test_m18_06_ai_proposals.py::test_accept_maps_a_missed_update_to_conflict`

### Requirement: Change requests can name one passage
Draft Studio SHALL let an editor send a `change_request` scoped to one passage: a finding's quote or text selected in the reading view. The request SHALL carry `passage {text, occurrence}` and the prompt input SHALL hold that quote. When the saved body no longer holds the passage, Studio SHALL refuse to preview or run until the user chooses a passage again or the whole draft (#200).

#### Scenario: Change a chosen passage
- **WHEN** an editor selects a sentence in the reading view and clicks **Change selected text**
- **THEN** Send to AI opens on **Make a change I describe** with that passage, and the preview and run payloads carry it
- **Slice:** S10
- **Tests:** `web/src/__tests__/DraftStudio.test.tsx`, `web/src/__tests__/SendToAI.test.tsx`, `web/src/__tests__/anchors.test.ts`, `tests/e2e/test_marketing_studio_e2e.py::test_j_studio_m18_06_passage_picker`
