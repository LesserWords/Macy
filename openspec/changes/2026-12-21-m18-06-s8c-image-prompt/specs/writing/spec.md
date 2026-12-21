## MODIFIED Requirements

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
- **WHEN** an editor accepts an `image_prompt` result or open-chat proposal on a slot of a `pass` draft
- **THEN** it is saved with `update_image_slot(prompt=…)` and an `unverified` `ai_action` or the `proposal_id` in `draft.edited`, the body is unchanged, the draft returns to `draft`, and the same accept on an `approved` draft, through `PATCH /drafts/{id}`, or with the hash of a slot prompt saved since is refused
- **Slice:** S1
- **Tests:** `tests/test_m18_06_image_api.py::test_image_prompt_accept_uses_slot_rules`, `tests/test_m18_06_image_prompt.py::test_slot_edit_records_an_unverified_ai_action`, `tests/test_m18_06_image_prompt.py::test_rest_slot_put_passes_the_ai_action`, `tests/test_m18_06_image_prompt.py::test_body_edit_cannot_claim_image_prompt`, `tests/test_m18_06_image_prompt.py::test_run_result_accept_refuses_a_slot_prompt_saved_since`, `tests/test_m18_06_image_prompt.py::test_image_prompt_proposal_is_accepted_as_a_slot_edit`, `tests/test_m18_06_image_prompt.py::test_image_prompt_proposal_on_approved_draft_is_refused`

## ADDED Requirements

### Requirement: Send to AI drafts an image prompt for one slot
The `image_prompt` draft action SHALL take a `slot_id` of the latest revision, load `prompts/image_prompt.md` through `get_image_prompt_prompt_and_version()` and return `{prompt}` without changing the draft. Integrated and local runs SHALL pass the S4 cost checks before the call and write one `usage_ledger` row with that `prompt_version` after it (`M18-06`, `ADR-016`, `ADR-047`).

#### Scenario: Preview names the slot and its passage
- **WHEN** a member previews `image_prompt` for an `inline` slot
- **THEN** the input has the slot and the text around its marker, a `hero` slot or a marker with no text next to it gets the whole body, and an unknown or missing `slot_id` is refused
- **Slice:** S1
- **Tests:** `tests/test_m18_06_image_prompt.py::test_image_prompt_preview_assembles_the_slot`, `tests/test_m18_06_image_prompt.py::test_image_prompt_needs_a_known_slot`, `tests/test_m18_06_image_prompt.py::test_slot_passage_falls_back_to_the_body`

#### Scenario: Spend is checked before the call and recorded after it
- **WHEN** an editor runs `image_prompt` on the integrated target with unknown cost, near the monthly cap, and within it, then on the local target
- **THEN** the first two are refused with no LLM call and no ledger row; each run that proceeds writes one `write` row tagged with the image prompt version
- **Slice:** S1
- **Tests:** `tests/test_m18_06_image_prompt.py::test_image_prompt_run_checks_the_cap_before_the_call`, `tests/test_m18_06_image_prompt.py::test_image_prompt_run_returns_a_prompt_and_writes_one_ledger_row`, `tests/test_m18_06_image_prompt.py::test_image_prompt_local_run_writes_a_free_ledger_row`

#### Scenario: Refused callers and drafts
- **WHEN** a viewer runs `image_prompt`, an editor runs it on another workspace's draft, or on an `approved` draft
- **THEN** each call is refused before any LLM call, and no ledger row is written
- **Slice:** S1
- **Tests:** `tests/test_m18_06_image_prompt.py::test_image_prompt_deny_cases`, `tests/test_m18_06_image_prompt.py::test_rest_image_prompt_preview_and_viewer_run`

#### Scenario: Open-chat proposal for a slot
- **WHEN** an open chat renders `macy_ai_action` with `kind=image_prompt` and calls `macy_propose_draft_edit` with `kind=image_prompt` and the slot
- **THEN** a pending proposal with that kind and slot is stored, the draft is unchanged, a proposal with a bad kind, a title or an unknown slot is refused, and Accept needs a confirmation when the slot prompt changed since
- **Slice:** S1
- **Tests:** `tests/test_m18_06_image_prompt.py::test_mcp_image_prompt_round_trip`, `tests/test_m18_06_image_prompt.py::test_image_prompt_proposal_input_rules`, `tests/test_m18_06_image_prompt.py::test_slot_proposal_is_stale_when_the_slot_prompt_changed`
