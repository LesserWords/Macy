# Design

> **Reference:** [proposal](proposal.md) · [audit](audit.md) · [tasks](tasks.md) · [ADR-047](../../../../docs/adr/ADR-047-send-to-ai-proposals-and-targets.md) · [ADR-048](../../../../docs/adr/ADR-048-passage-anchors-and-image-slots.md) · [ADR-016](../../../../docs/adr/ADR-016-spend-control.md) · [ADR-037](../../../../docs/adr/ADR-037-team-rbac-and-magic-invites.md)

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
   - `web/src/lib/anchors.ts` turns an anchor into a range of the text the reader sees (`web/src/lib/mdparse.ts`, the parser Studio renders with). The server image-anchor check (S7) matches markers only.
   - When the text changes and a quote is gone, the item says **Not found in the text** and keeps working.
2. **Quote matching now, explicit anchors later.**
   - Studio reads the quote from `Finding.detail` (leading `"…"`). Slice S2 adds an optional `Finding.quote`, filled by the reviewer and the evaluator; it is additive, and `schema_version` stays 1.
   - Revisit when fewer than 90 % of findings resolve on the J-STUDIO fixtures.
3. **Reading layout.** The panel is `lg:sticky` with `max-height: calc(100dvh - <bar>)` and `overflow-y: auto`. Under `lg` it is a bottom drawer: a native `<dialog>`, opened from **Notes (n)** in the sticky bar or by a marker. Panel tabs:
   - **Findings:** quality and review;
   - **Facts;**
   - **Checklist;**
   - **Images.**
4. **Send to AI = an action, a subject and a target** (`ADR-047`). `services.build_ai_action(kind, subject, instructions, passage?)` (draft kinds) and `services.build_brief_ai_action(kind, brief, instructions)` (brief kinds, in `editorial-pipeline`) share one assembly helper and return `{template_id, prompt_version, input, prompt_text, output_schema}`. Every target uses this one assembly. As built, S9 brief previews build from the cited documents only and are labelled an estimate; S5 must share one assembly with the run for the local target of briefs.
5. **Draft actions return proposals.**
   - Proposals call `rewrite.rewrite_draft` with two new modes:
     - `apply_findings`, with the findings in the input;
     - `change_request`, with the instructions and the optional passage.
   - The input is the **saved** draft, so manual edits stay. Studio asks to save unsaved edits first.
   - **As built in S3a:** the input holds the stored payload as saved (its `ContentDraft` keys), not a re-validated model, so the preview shows exactly the saved draft. The run (S4) sends `action["input"]` as it is to `llm.structured_call` with the `rewrite_draft` template, so a non-OpenRouter call gets `prompt_text` byte for byte (`test_chat_prompt_matches_server_assembly`); OpenRouter gets the same input dict as a separate message. `rewrite.rewrite_draft(..., extra=)` takes the same modes for callers that hold a `ContentDraft`. The preview returns `base_body_sha256` (SHA-256 of the stored `body_md`, UTF-8); whether S4's accept check also covers the title stays S4's choice (#133).
   - **Accept** sends `PATCH /drafts/{id}`, so the status returns to `draft` and needs a check.
   - The old `POST /drafts/{id}/fix` is removed in S4. Only Studio calls it. The `admin-ui` delta removes the live **Draft Studio API routes** requirement and adds **Draft Studio routes after Send to AI** without `/fix`, and S4 retargets `test_draft_studio_routes_roundtrip`, `test_viewer_cannot_change_draft` and `test_budget_cap_is_plain_language` in `tests/test_m15_03_draft_studio_api.py`.
   - **Until S15** (no `ai_proposals` table yet), **Accept** is a `PATCH /drafts/{id}` that also sends `base_body_sha256`, the hash of the body the action read. `edit_draft` gets an optional `expected_body_sha256` and refuses with a conflict when the saved body changed, so another editor's edit is never overwritten. `draft.edited` carries `ai_action {kind, target}` and the actor; until S15 this is **unverified client metadata**, with no `proposal_id` and no once-only check (accepted provenance gap).
   - `run_ai_action` refuses a draft that is not in `EDITABLE_DRAFT_STATUSES` (`approved`, `evaluating`, `published`, `declined`) before any LLM call, because **Accept** could not save the result.
   - **From S15** every stored proposal (chat round trip) is accepted through `accept_ai_proposal`: it checks the workspace, the draft and once-only, and `draft.edited` carries `proposal_id`.
6. **Brief actions create a new brief version.** `force_regenerate` + `research_depth` or `revise_brief` create the version. Gate 1 is already passed, and old versions stay. They support the integrated and local targets only. The open chat for briefs is deferred (structured JSON paste-back has poor fit).
7. **Targets.**

   | Target | Runs where | Cost | Result path |
   |---|---|---|---|
   | `integrated` | server, workspace `llm` | estimate shown; projected check against the monthly cap; `usage_ledger` | proposal in the response |
   | `local` | server, `llm_local` (`ollama` or `openai_compat`); `require_local_llm_url` runs after `validate_llm_base_url`, at save and when the adapter is built, and needs every resolved address loopback (`127.0.0.0/8`, `::1`) or RFC 1918 / ULA (`fc00::/7`), and none link-local, unspecified, multicast or metadata (`169.254.0.0/16`, `fd00:ec2::254`). No fallback: without `llm_local` the action fails | US$ 0, `usage_ledger` row with vendor `custom`; public hosts are refused. The adapter's transport is pinned to the checked addresses with no redirects, and a non-loopback private host needs `free_local` (#151), so a LAN proxy to a paid service runs free only by the admin's choice. | proposal in the response |
   | `chat` | user's chat app | US$ 0 in Macy | paste back (S3) or `macy_propose_draft_edit` (S15) → proposal |

8. **Cost estimate** (`POST .../ai-actions/preview`, no LLM call; `POST` because the instructions and passage can be long).
   - **Tokens in:** `ceil(len(prompt_text) / 4)`.
   - **Tokens out:** `1.1 ×` the tokens of the draft JSON for drafts (the result is a whole `ContentDraft`; reasoning tokens are not counted, so the 1.5× margin of the projected check covers them), or the median output tokens of earlier `brief` rows for briefs.
   - **Rate:** `sum(cost_usd) / sum(input_tokens + output_tokens)` over the last 90 days of `usage_ledger` rows for this workspace, stage and model, counting only rows of the integrated adapter's vendor with `cost_usd > 0` (`custom` and `fake` rows at US$ 0 would pull the estimate down). If there are none, use any model of that vendor for the stage. If there are still none, the estimate is `unknown`. When the workspace `llm` is not OpenRouter, its calls are recorded at US$ 0, so the preview says **Cost not tracked** and the run needs the same confirmation as `unknown`.
   - **Projected check:** before an integrated call, `budget.check_monthly_budget` gets a new `estimated_cost` argument (`estimate × 1.5`) and refuses when month spend plus it reaches the campaign monthly cap (`ADR-016`). Nothing is held. The run cap does not apply to draft actions: an AI action has no run. Brief and write actions are metered on the idea's run, so its run cap also refuses them (`check_run_budget` with the same 1.5 × margin, run status unchanged). An `unknown` estimate needs the confirm box **Send without an estimate**. Search API costs of brief regeneration are labelled **not included**.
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
     - The update works on the latest revision only, runs `WHERE status = <status read>`, and writes `draft.image_asset_set` (or `draft.edited` for text) with the actor.
     - **No lost updates.** Both writers merge in SQL instead of writing a Python snapshot: `update_image_slot` sets one slot with `jsonb_set(payload, '{image_slots,<i>}', …)` after locating it by `id`, and S8a changes `edit_draft` / `update_draft_payload` to `payload || %(changes)s`. A slot change and a concurrent body edit both survive.
     - `asset_url` alone is allowed in `EDITABLE_DRAFT_STATUSES` and `approved`, and keeps the status and Gate 2 state. `alt_text` or `prompt` follow `update_draft_payload`: `EDITABLE_DRAFT_STATUSES` only, and the draft returns to `draft`. `evaluating`, `published` and `declined` are refused, and so is an `approved` draft for text edits.
     - `asset_url` must be `https` and pass `validate_safe_url(url, is_production=True)`.
     - **`image_prompt` results** have no `PATCH` path: Studio accepts them with `update_image_slot(prompt=…)`, under the text rules above.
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

    **Placement** (`ADR-042`, as built: core services have no `ACTION_CAPABILITY` entry). Every new service gets an `ACTION_ROLES` entry. Only `editorial-pipeline` services are listed in a manifest's `services`; core services are not, so `test_m16_01_capability_enforcement.py` keeps passing. `_authorize` checks the service name, not the kind, so brief actions are separate services: `build_ai_action` and `run_ai_action` reject brief kinds with a validation error.

    | Service / tool | `ACTION_ROLES` | Capability |
    |---|---|---|
    | `build_ai_action` (preview, draft kinds only), MCP prompt `macy_ai_action` | read | core: no manifest `services` entry (MCP prompts are not listed in manifests) |
    | `run_ai_action` (draft kinds only) | write | core |
    | `build_brief_ai_action`, `run_brief_ai_action` (`regenerate_brief`, `revise_brief`) | read, write | `editorial-pipeline` |
    | `propose_draft_edit` (MCP `macy_propose_draft_edit`), `accept_ai_proposal`, `discard_ai_proposal` | write | core; MCP tool in `core-compliance` `mcp_tools` |
    | `list_ai_proposals`, `list_publications` | read | core |
    | `update_image_slot` (MCP `macy_set_image_asset`, CLI `image-asset`) | write | core; MCP tool in `core-compliance` `mcp_tools` |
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
