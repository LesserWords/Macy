# ADR-048: Passage Anchors by Quote Matching and Image Slots in the Draft Contract

**Status:** Accepted · **Date:** 2026-12-15 · **Deciders:** Product owner
**Related:** features `F12`, `F13`, `F14`, `F15`, `F17`, `F19`, `ADR-002`, `ADR-028`, `ADR-036`, `ADR-047`

> **Reference:** [M18-06 change](../../openspec/changes/archive/2026-12-15-m18-06-studio-parity-send-to-ai/proposal.md) · [design](../../openspec/changes/archive/2026-12-15-m18-06-studio-parity-send-to-ai/design.md) · [ADR-047](ADR-047-send-to-ai-proposals-and-targets.md)

## Context

- **Claims already match by text.** Draft Studio links claims to the text by `text.includes(claim.text)`.
- **Findings have no anchor field.** The reviewer writes `"<quote>" — <fix>` in `Finding.detail`, and deterministic checks have no passage.
- **The owner wants to jump both ways:** from an item to its passage, and from a marker in the text to its item.
- **Drafts carry no image plan.** Exports have no image, and JSON-LD `Article.image` is never set.
- **New fields cost tokens.** The model must keep any anchor or image field through every revision and rewrite. Each field adds tokens to every write, evaluate, review and rewrite call, and the budget is US$ 11 a month.

## Options considered

| Option | Complexity | Token cost | Fit |
|---|---|---|---|
| **A. One anchor union: `quote` (text match) for claims and findings, `marker` (`<!-- macy:image id -->`) for image slots, `document` for whole-draft checks** (chosen) | Low | Small, not measured: one short `quote` per finding | Works on current data; one resolver for Studio |
| B. Character offsets in every finding and claim | Medium | Low | Break on every edit; LLMs count offsets badly |
| C. Block IDs in `body_md` for every paragraph | High | +5–10 % on each call | Stable, but every write and rewrite must keep the IDs; diffs get noisy |
| D. Image slots as a separate stage after Gate 2 | Medium | One more call per draft | Slots miss the reviewer, and placement is guessed later |

## Decision

Select **Option A**, with image slots written in the same `write` call.

1. **Anchor union:** `{kind: "quote", text, occurrence}` | `{kind: "marker", id}` | `{kind: "document"}`. `web/src/lib/anchors.ts` resolves it on the text the reader sees (Markdown syntax stripped, Unicode and typographic quotes folded), with the same parser Studio renders, so a passage is found exactly when Studio can mark it. S7's server `image_anchor` check is separate: it only matches markers, which need no text rules.
2. **`Finding.quote`.** It is an optional, additive field (`schema_version` stays 1), filled by the reviewer and the evaluator. If it is empty, consumers read the leading `"…"` of `detail`.
3. **Unresolved anchors stay visible.** The item says **Not found in the text**. It is never dropped.
4. **`EditorialBrief.image_ideas`** (optional) and **`ContentDraft.image_slots`** (optional). A slot has:
   - `id`, `purpose` (`hero`, `inline`, `diagram`, `social`), `anchor`;
   - `prompt`, `alt_text`, `aspect_ratio`, `style_notes`;
   - `asset_url`.

   `inline` and `diagram` slots use a marker. `hero` sits at the top, and `social` has no marker.

   As built in S7, `anchor` is not a stored field: it follows from `purpose` (`marker` with the slot `id` for `inline` and `diagram`, `document` for `hero` and `social`). This keeps the model from emitting anchor tokens. `id` and `aspect_ratio` are plain strings, so one bad value fails a non-critical check and not the whole draft. `purpose` is a closed set: an unknown value fails validation of the brief or draft. `asset_url` is left out of the model schema and dropped from model output on every write, revision and rewrite, so nothing sets it until S8, then only `update_image_slot`; a rewrite takes only `prompt` and `alt_text` from the model, matched by slot id.
5. **Format pack limits:** `image_slots: {min, max, require_hero}` in `format.yaml`. The deterministic checks are not critical.
6. **Assets.** Slots change only through `services.update_image_slot`, never through `PATCH /drafts/{id}`, on the latest revision only, guarded by `WHERE status = <status read>`, with an event naming the actor (`draft.image_asset_set`, or `draft.edited` for text). Both `update_image_slot` and the inline edit merge in SQL (`jsonb_set` for one slot, `payload || changes` for fields), so concurrent slot and body edits do not overwrite each other. `asset_url` (`https`, public host) is allowed in `EDITABLE_DRAFT_STATUSES` and `approved` and does not reset Gate 2. `alt_text` and `prompt` follow `update_draft_payload`: editable statuses only, back to `draft`. An `image_prompt` AI result is accepted through `update_image_slot(prompt=…)` under the same text rules. `evaluating`, `published` and `declined` are refused. JSON-LD `image` comes only from a delivered `hero`. Exports write placeholders until delivery, with slot IDs matching `^[a-z0-9-]{1,32}$`, comment-safe prompts, escaped alt text and encoded URLs.
7. **Switch:** `CampaignConfig.image_briefs` (default `true`). The cost is about +10–15 % of a draft's LLM tokens.

```mermaid
flowchart LR
    F["Finding / claim"] -->|"quote"| R["anchors.ts resolver"]
    S["Image slot"] -->|"marker"| R
    D["Whole-draft check"] -->|"document"| R
    R --> T["Passage in text"]
    T -->|"marker click"| F
```

## Consequences

- **Easier:**
  - one model for findings, claims and images;
  - few anchor tokens: findings gain one short `quote` each and the reviewer no longer repeats it in `detail` (not measured; the evals record no token counts);
  - image work starts at Gate 2, with prompts ready to copy.
- **Harder:**
  - quotes drift after edits;
  - duplicate sentences need `occurrence`, and `Finding` has no `occurrence` yet, so a finding on a repeated sentence marks its first copy (S3a: a Send to AI passage carries `occurrence`, and an applied finding sends its `quote` and the whole body, so `Finding` keeps no `occurrence`);
  - markers must survive rewrites (checked by `image_anchor`);
  - webhook consumers get a new optional field.

## Revisit when

- Fewer than 90 % of findings resolve to a passage on the J-STUDIO fixtures or in a month of real drafts. Move to block IDs (Option C) for findings only.
- Image-slot tokens pass 20 % of a draft's LLM cost in `usage_ledger`. Move slots to an opt-in cheap-model stage (Option D).

## Action items

- [x] `M18-06` S2 — anchors, `Finding.quote`, review findings in Studio.
- [x] `M18-06` S7 — image-slot contract, prompts, pack limits, checks (#166).
- [x] `M18-06` S8 — Studio slots, exports, MCP and CLI asset setting (#202, #210).
