# Design

> **Reference:** [proposal](proposal.md) · [audit](audit.md) · [tasks](tasks.md) · [ADR-047](../../../docs/adr/ADR-047-send-to-ai-proposals-and-targets.md) · [ADR-048](../../../docs/adr/ADR-048-passage-anchors-and-image-slots.md) · [ADR-016](../../../docs/adr/ADR-016-spend-control.md) · [ADR-037](../../../docs/adr/ADR-037-team-rbac-and-magic-invites.md)

## Context

- Studio calls only `/api/v1` (`App.tsx`). Every Studio gap needs a REST route over an existing `engine.services` function first.
- `engine/production/rewrite.py` already has `improve`, `simplify`, `seo_optimize` and `adapt_brand`. It returns a `ContentDraft` and stores nothing, so it fits a proposal flow.
- `llm.structured_call` gives non-OpenRouter adapters `template + "\n\nInput:\n" + JSON`. The open-chat prompt reuses this format.
- Claims are matched to the text by `text.includes(claim.text)` (`web/src/lib/markdown.tsx:38`). The reviewer writes `"<quote>" — <fix>` in `Finding.detail` (`prompts/review.md:15`).

## Decisions

1. **One passage-anchor model** (`ADR-048`).
   - Every linkable item gets one anchor:
     - `{kind: "quote", text, occurrence}` for claims and findings;
     - `{kind: "marker", id}` for image slots (`<!-- macy:image <id> -->` in `body_md`);
     - `{kind: "document"}` for checks with no passage (word count).
   - `web/src/lib/anchors.ts` turns an anchor into a text range. The server uses the same rules for the image-anchor check.
   - When the text changes and a quote is gone, the item says **Not found in the text** and keeps working.
2. **Quote matching now, explicit anchors later.**
   - Studio reads the quote from `Finding.detail` (leading `"…"`). Slice S2 adds an optional `Finding.quote`, filled by the reviewer and the evaluator; it is additive, and `schema_version` stays 1.
   - Revisit when fewer than 90 % of findings resolve on the J-STUDIO fixtures.
3. **Reading layout.** The panel is `lg:sticky` with `max-height: calc(100dvh - <bar>)` and `overflow-y: auto`. Under `lg` it is a bottom drawer: a native `<dialog>`, opened from **Notes (n)** in the sticky bar or by a marker. Panel tabs:
   - **Findings:** quality and review;
   - **Facts;**
   - **Checklist;**
   - **Images.**
4. **Send to AI = an action, a subject and a target** (`ADR-047`). `services.build_ai_action(kind, subject, instructions, passage?)` returns `{template_id, prompt_version, input, prompt_text, output_schema}`. Every target uses this one assembly.
5. **Draft actions return proposals.**
   - Proposals call `rewrite.rewrite_draft` with two new modes:
     - `apply_findings`, with the findings in the input;
     - `change_request`, with the instructions and the optional passage.
   - The input is the **saved** draft, so manual edits stay. Studio asks to save unsaved edits first.
   - **Accept** sends `PATCH /drafts/{id}`, so the status returns to `draft` and needs a check.
   - The old `POST /drafts/{id}/fix` is removed in S4. Only Studio calls it. The `admin-ui` delta modifies the live **Draft Studio API routes** requirement, and S4 retargets `test_draft_studio_routes_roundtrip`, `test_viewer_cannot_change_draft` and `test_budget_cap_is_plain_language` in `tests/test_m15_03_draft_studio_api.py`.
   - Accepting checks that the proposal belongs to the same workspace and draft, and the `draft.edited` event carries `proposal_id`, the target and the actor.
6. **Brief actions create a new brief version.** `force_regenerate` + `research_depth` or `revise_brief` create the version. Gate 1 is already passed, and old versions stay. They support the integrated and local targets only. The open chat for briefs is deferred (structured JSON paste-back has poor fit).
7. **Targets.**

   | Target | Runs where | Cost | Result path |
   |---|---|---|---|
   | `integrated` | server, workspace `llm` | estimate shown; projected check against the monthly cap; `usage_ledger` | proposal in the response |
   | `local` | server, `llm_local`: `ollama`, or `openai_compat` on a loopback or private IP literal, `localhost`, `host.docker.internal` or a single-label name | US$ 0, `usage_ledger` row with vendor `custom`; a public host is refused at save, so a paid endpoint never runs as free | proposal in the response |
   | `chat` | user's chat app | US$ 0 in Macy | paste back (S3) or `macy_propose_draft_edit` (S15) → proposal |

8. **Cost estimate** (`POST .../ai-actions/preview`, no LLM call; `POST` because the instructions and passage can be long).
   - **Tokens in:** `ceil(len(prompt_text) / 4)`.
   - **Tokens out:** `1.1 ×` the body tokens for drafts, or the median output tokens of earlier `brief` rows for briefs.
   - **Rate:** `sum(cost_usd) / sum(input_tokens + output_tokens)` over the last 90 days of `usage_ledger` rows for this workspace, stage and model. If there are none, use any model for the stage. If there are still none, the estimate is `unknown`.
   - **Projected check:** before an integrated call, `budget.check_monthly_budget` gets a new `estimated_cost` argument (`estimate × 1.5`) and refuses when month spend plus it reaches the campaign monthly cap (`ADR-016`). Nothing is held. The run cap does not apply: an AI action has no run. An `unknown` estimate needs the confirm box **Send without an estimate**. Search API costs of brief regeneration are labelled **not included**.
9. **Image slots** (`ADR-048`).
   - The brief adds `image_ideas[]` (`section`, `purpose`, `idea`). The writer returns `image_slots[]` and puts one marker per `inline`/`diagram` slot. `hero` sits at the top and `social` has no marker.
   - `format.yaml` gets `image_slots: {min, max, require_hero}`:
     - `blog-short`: 1–2;
     - `blog`: 2–4;
     - `blog-long`: 3–6.
   - Checks are deterministic and never critical:
     - `image_alt_text`: present, ≤ 125 characters, not the prompt;
     - `image_slot_count`;
     - `image_anchor`: marker and slot 1:1, unique IDs;
     - `image_aspect_ratio` in `16:9`, `4:3`, `3:2`, `1:1`, `9:16`.
   - Slots change only through `services.update_image_slot` (`PUT /drafts/{id}/image-slots/{slot}`, `macy_set_image_asset`, CLI `macy image-asset`). `EDITABLE_DRAFT_FIELDS` stays as it is, so `PATCH /drafts/{id}` cannot touch slots.
     - The update runs `WHERE status = <status read>` and writes `draft.image_asset_set` with the actor. `published` and `declined` drafts are refused.
     - `asset_url` alone keeps the status and Gate 2 state; `alt_text` or `prompt` returns the draft to `draft`, like an inline edit.
     - `asset_url` must be `https` and pass `validate_safe_url(url, is_production=True)`.
   - **Export safety:** slot IDs match `^[a-z0-9-]{1,32}$`; `--` and `>` are neutralised in placeholder comments; alt text is Markdown-escaped; URLs are written percent-encoded.
   - Campaign switch `config.image_briefs` (default `true`).
   - **Token cost** (a 1,600-word draft, about 2,400 output tokens):
     - writer: +300–400 output tokens (about 4 slots);
     - `brief`, `evaluate`, `review` and each rewrite: +150–400 input tokens each;
     - total: about +10–15 % of a draft's LLM tokens.
10. **RBAC** (`ADR-037`, `ADR-042`): enforced in `engine.services`, and Studio disables each control with a reason.

    | Action | viewer | editor | admin/owner |
    |---|---|---|---|
    | Preview or copy a prompt, copy an image prompt | ✓ | ✓ | ✓ |
    | Run `integrated` or `local`, accept a proposal, set an asset | — | ✓ | ✓ |
    | Gate decisions | unchanged | unchanged | unchanged |
    | Campaign, sitemap import, `llm_local` settings | — | — | ✓ |
    | Run with options, re-run a stage | — | ✓ | ✓ |

    **Placement** (`ADR-042`): each new service gets an `ACTION_ROLES` entry and sits in one capability manifest; the MCP tools go in the same manifest's `mcp_tools`.

    | Service / tool | `ACTION_ROLES` | Capability |
    |---|---|---|
    | `build_ai_action` (preview), MCP prompt `macy_ai_action` | read | `core-compliance`; brief kinds also need `editorial-pipeline` |
    | `run_ai_action` | write | `core-compliance`; brief kinds also need `editorial-pipeline` |
    | `propose_draft_edit` (MCP `macy_propose_draft_edit`), `accept_ai_proposal`, `discard_ai_proposal` | write | `core-compliance` |
    | `list_ai_proposals`, `list_publications` | read | `core-compliance` |
    | `update_image_slot` (MCP `macy_set_image_asset`, CLI `image-asset`) | write | `core-compliance` |
    | `get_brief_for_idea`, `estimate_campaign_cost` | read | `editorial-pipeline` |
    | `rerun_stage` | write | `editorial-pipeline` |
    | `import_sitemap` (exists) | admin | `editorial-pipeline` (exists) |

11. **i18n.**
    - UI strings go in the new namespaces `ai`, `anchors` and `images` in `web/src/locales/{pt-BR,en-US}.json`; the parity test covers both.
    - Money uses `Intl.NumberFormat(uiLocale, {currency: "USD"})`.
    - Prompts follow the **campaign** content locale, not the UI locale. The chat return note uses the content locale.

```mermaid
flowchart LR
    I["Finding, claim, image slot, passage"] -->|"Send to AI"| P["Preview: prompt + US$ + budget"]
    P -->|"integrated / local"| S["engine.services → rewrite_draft"]
    P -->|"chat"| C["Copy or MCP prompt"]
    C -->|"paste or macy_propose_draft_edit"| R["Proposal"]
    S --> R
    R -->|"Accept (diff)"| E["PATCH draft → status draft → check"]
    E --> G["Gate 2: human decides"]
```

## Risks

- **A rewrite drops citations.** Mitigation: the diff lists removed claim quotes, and the check re-verifies them.
- **Quote drift after edits.** Mitigation: unresolved items stay visible; Decision 2 sets the trigger for explicit anchors.
- **The estimate is wrong on a new model.** Mitigation: label the basis (**from 14 earlier calls** or **unknown**), and keep the 1.5× margin in the projected check.
- **`M18-05` adds a DB `CHECK` on inheritable ports.** `llm_local` stays per workspace (machine-specific) and needs no change there. Port registration in `engine/integrations/registry.py` may conflict: rebase after `M18-05`.
