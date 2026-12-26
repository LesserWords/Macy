# writing Delta Specification

## ADDED Requirements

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
