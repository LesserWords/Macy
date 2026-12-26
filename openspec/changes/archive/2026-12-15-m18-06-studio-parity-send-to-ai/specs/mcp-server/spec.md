# mcp-server Delta Specification

## ADDED Requirements

### Requirement: Open-chat round trip for AI actions
The MCP server SHALL register the prompt `macy_ai_action`, which renders the same text as the Studio preview, and the tool `macy_propose_draft_edit(workspace_id, draft_id, base_revision, base_body_sha256, body_md, title?, meta_description?, note?)`, which stores a proposal. Neither SHALL change a draft, create a revision or decide a gate. The tool SHALL require `editor` or higher (`M18-06`, `ADR-047`).

#### Scenario: Chat client returns a proposal
- **WHEN** a connected chat client renders `macy_ai_action` for `apply_findings` and calls `macy_propose_draft_edit` with the result
- **THEN** Studio lists the proposal with its diff, and the draft is unchanged until an editor accepts it
- **Tests:** `tests/test_m18_06_ai_proposals.py::test_mcp_round_trip_creates_proposal_only`

#### Scenario: Stale proposal
- **WHEN** `base_revision` differs from the draft's current revision, or `base_body_sha256` differs from the hash of the current body
- **THEN** Studio marks the proposal **Based on an older version** and shows the diff against the current text; accepting it needs a matching `base_body_sha256` or `confirm_stale: true`, otherwise it fails with a conflict
- **Known gap:** only the body hash and the revision count as stale; a title or description changed since is overwritten when the editor accepts a proposal that carries one.
- **Tests:** `tests/test_m18_06_ai_proposals.py::test_stale_proposal_flagged`

#### Scenario: Viewer cannot propose or discard
- **WHEN** a `viewer` calls `macy_propose_draft_edit`, or discards a proposal through the API
- **THEN** both fail with `PERMISSION_DENIED`; no proposal is stored and none is discarded
- **Tests:** `tests/test_m18_06_ai_proposals.py::test_viewer_cannot_propose`, `tests/test_m18_06_ai_proposals.py::test_viewer_cannot_discard`

### Requirement: Accepting a proposal is scoped and traced
From S15, accepting a stored proposal SHALL require that its workspace and draft match the request, SHALL go through the inline edit, and SHALL write a `draft.edited` event whose payload holds `proposal_id`, the target (always `chat`; the tool takes no action kind, so none is recorded) and, as `actor_user_id`, the accepting editor. A proposal SHALL be accepted at most once (`M18-06`, `ADR-047`).

#### Scenario: Proposal from another workspace or draft
- **WHEN** an editor of workspace A accepts a proposal ID that belongs to workspace B, or to another draft of A
- **THEN** the call fails as not found, and neither draft changes
- **Tests:** `tests/test_m18_06_ai_proposals.py::test_accept_refuses_foreign_proposal`

#### Scenario: Accepted edit names its proposal
- **WHEN** an editor accepts a proposal
- **THEN** the draft returns to `draft`, the `draft.edited` event carries the `proposal_id`, and accepting it again fails
- **Tests:** `tests/test_m18_06_ai_proposals.py::test_accept_records_proposal_id`

#### Scenario: Limits and locked drafts
- **WHEN** a proposal text is longer than the REST caps (body 200000, title 300, description 500, note 2000), has a malformed hash, or the draft already has 20 pending proposals
- **THEN** it is refused and nothing is stored; accepting on an `approved`, `evaluating` or `published` draft fails and the proposal stays pending
- **Tests:** `tests/test_m18_06_ai_proposals.py::test_propose_refuses_oversized_or_malformed`, `tests/test_m18_06_ai_proposals.py::test_pending_proposals_are_capped`, `tests/test_m18_06_ai_proposals.py::test_accept_refused_on_a_locked_draft`

#### Scenario: A save during accept is not overwritten
- **WHEN** another session saves the draft while an editor accepts a proposal
- **THEN** the save waits for the accept (row lock), and a save that still lands after the check makes the accept fail with `DRAFT_CHANGED`
- **Tests:** `tests/test_m18_06_ai_proposals.py::test_accept_locks_the_draft_until_the_write`, `tests/test_m18_06_ai_proposals.py::test_accept_refuses_a_body_changed_since_the_check`

### Requirement: Image asset tool
The MCP server SHALL register `macy_set_image_asset(workspace_id, draft_id, slot_id, asset_url)` with the same URL rule, status guard and event as the REST route. It SHALL require the `editor` role or higher (`M18-06`, `ADR-048`).

#### Scenario: Agent delivers an asset
- **WHEN** an editor's chat client calls `macy_set_image_asset` with an `https` URL for an existing slot
- **THEN** the slot has the URL and the draft status is unchanged
- **Tests:** `tests/test_m18_06_image_api.py::test_mcp_set_image_asset`
