# Proposal

**Plan Item:** `M18-06` S8c — Send to AI for image slot prompts
**Issue:** #211
**Features:** `F15`
**ADRs:** `ADR-016`, `ADR-047`, `ADR-048`

## Why

S8a (#202) and S8b (#210) shipped image slots in the service, export, MCP, CLI and Studio. No Send to AI action exists for a slot prompt: `DRAFT_AI_ACTION_KINDS` has no `image_prompt` kind.

## What Changes

- **New draft action kind `image_prompt`** with a `slot_id` parameter, on the preview, integrated, local and open-chat targets.
  - It uses `prompts/image_prompt.md` through `get_image_prompt_prompt_and_version()` and stores the tag as `prompt_version`.
  - Its input is the slot, the draft title, the passage at the slot marker (the whole body for `hero` and `social`), the brand voice, the locale and optional instructions. Its output is `{prompt}`.
  - Spend follows S4: unknown cost needs `confirm_unknown_cost`; month spend plus 1.5 times the estimate must stay under the cap; one `usage_ledger` row (stage `write`) after the call.
- **Accept only through `update_image_slot(prompt=…)`.** It is refused on `approved` and returns the draft to `draft`. A `PATCH /drafts/{id}` edit cannot claim the `image_prompt` kind.
- **Open-chat proposals carry a kind.** `ai_proposals` gains `kind` (`draft_edit` or `image_prompt`) and `slot_id`. `macy_propose_draft_edit` takes `kind` and `slot_id`; the inbox accepts an `image_prompt` proposal through the slot route.
- **Studio (S2):** a **Send to AI** button on each image slot card, paste-back, and inbox rows for slot proposals.

## Impact

- `writing` spec: one requirement modified, one added.
- `admin-ui` spec: changed in S2.
- Migration `20261221000001_ai_proposal_kind.sql`.
