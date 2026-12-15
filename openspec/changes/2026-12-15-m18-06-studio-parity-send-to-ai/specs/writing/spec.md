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
Image slots SHALL change only through `services.update_image_slot` (REST `PUT /drafts/{id}/image-slots/{slot}`, MCP, CLI), never through `PATCH /drafts/{id}`. It SHALL update the slot with `WHERE status = <status read>`, SHALL write `draft.image_asset_set` with the actor, and SHALL refuse `published` and `declined` drafts. `asset_url` alone keeps the status; `alt_text` or `prompt` returns it to `draft` (`M18-06`, `ADR-048`).

#### Scenario: Asset on an approved draft
- **WHEN** an editor sets `asset_url` on a slot of an `approved` draft
- **THEN** the status stays `approved`, and one `draft.image_asset_set` event names the editor and the slot
- **Tests:** `tests/test_m18_06_image_api.py::test_asset_url_keeps_gate_state`

#### Scenario: Status changed meanwhile, or draft published
- **WHEN** the draft status changes between the read and the update, or the draft is `published`
- **THEN** the call fails with a conflict, and the slot is unchanged
- **Tests:** `tests/test_m18_06_image_api.py::test_slot_update_guarded_by_status`
