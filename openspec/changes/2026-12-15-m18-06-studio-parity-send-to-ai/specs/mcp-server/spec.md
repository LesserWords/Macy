# mcp-server Delta Specification

## ADDED Requirements

### Requirement: Open-chat round trip for AI actions
The MCP server SHALL register the prompt `macy_ai_action`, which renders the same text as the Studio preview, and the tool `macy_propose_draft_edit`, which stores a proposal for Studio. Neither SHALL change draft status, create a revision, or decide a gate. Both SHALL enforce workspace membership, and the tool SHALL require `editor` or higher (`M18-06`, `ADR-047`).

#### Scenario: Chat client returns a proposal
- **WHEN** a connected chat client renders `macy_ai_action` for `apply_findings` and calls `macy_propose_draft_edit` with the result
- **THEN** Studio lists the proposal with its diff, and the draft is unchanged until an editor accepts it
- **Tests:** `tests/test_m18_06_ai_proposals.py::test_mcp_round_trip_creates_proposal_only`

#### Scenario: Stale proposal
- **WHEN** `base_revision` differs from the draft's current revision, or the body changed since the prompt was rendered
- **THEN** Studio marks the proposal **Based on an older version** and shows the diff against the current text
- **Tests:** `tests/test_m18_06_ai_proposals.py::test_stale_proposal_flagged`

### Requirement: Image asset tool
The MCP server SHALL register `macy_set_image_asset(workspace_id, draft_id, slot_id, asset_url)` with the same `https` rule and gate behaviour as the REST route. It SHALL require the `editor` role or higher (`M18-06`, `ADR-048`).

#### Scenario: Agent delivers an asset
- **WHEN** an editor's chat client calls `macy_set_image_asset` with an `https` URL for an existing slot
- **THEN** the slot has the URL and the draft status is unchanged
- **Tests:** `tests/test_m18_06_image_api.py::test_mcp_set_image_asset`
