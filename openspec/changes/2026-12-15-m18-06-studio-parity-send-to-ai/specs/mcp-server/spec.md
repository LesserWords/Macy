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
- **Tests:** `tests/test_m18_06_ai_proposals.py::test_stale_proposal_flagged`

#### Scenario: Viewer cannot propose or discard
- **WHEN** a `viewer` calls `macy_propose_draft_edit`, or discards a proposal through the API
- **THEN** both fail with `PERMISSION_DENIED`; no proposal is stored and none is discarded
- **Tests:** `tests/test_m18_06_ai_proposals.py::test_viewer_cannot_propose`, `tests/test_m18_06_ai_proposals.py::test_viewer_cannot_discard`

### Requirement: Accepting a proposal is scoped and traced
From S15, accepting a stored proposal SHALL require that its workspace and draft match the request, SHALL go through the inline edit, and SHALL write a `draft.edited` event whose payload holds `proposal_id`, the target and the actor. A proposal SHALL be accepted at most once (`M18-06`, `ADR-047`).

#### Scenario: Proposal from another workspace or draft
- **WHEN** an editor of workspace A accepts a proposal ID that belongs to workspace B, or to another draft of A
- **THEN** the call fails as not found, and neither draft changes
- **Tests:** `tests/test_m18_06_ai_proposals.py::test_accept_refuses_foreign_proposal`

#### Scenario: Accepted edit names its proposal
- **WHEN** an editor accepts a proposal
- **THEN** the draft returns to `draft`, the `draft.edited` event carries the `proposal_id`, and accepting it again fails
- **Tests:** `tests/test_m18_06_ai_proposals.py::test_accept_records_proposal_id`

### Requirement: Image asset tool
The MCP server SHALL register `macy_set_image_asset(workspace_id, draft_id, slot_id, asset_url)` with the same URL rule, status guard and event as the REST route. It SHALL require the `editor` role or higher (`M18-06`, `ADR-048`).

#### Scenario: Agent delivers an asset
- **WHEN** an editor's chat client calls `macy_set_image_asset` with an `https` URL for an existing slot
- **THEN** the slot has the URL and the draft status is unchanged
- **Tests:** `tests/test_m18_06_image_api.py::test_mcp_set_image_asset`
