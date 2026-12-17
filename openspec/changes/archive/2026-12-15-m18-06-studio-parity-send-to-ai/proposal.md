# Proposal

**Plan Item:** `M18-06` — Draft Studio reading layout and passage anchors, Send to AI (integrated, local or open chat), image briefs, and Studio parity with API/MCP/CLI
**Issues:** #130 (S1) to #145 (S16), one per slice
**Features:** `F10`, `F12`, `F13`, `F14`, `F15`, `F17`, `F19`, `F21`
**ADRs:** `ADR-002`, `ADR-016`, `ADR-028`, `ADR-031`, `ADR-035`, `ADR-036`, `ADR-037`, `ADR-042`, `ADR-047`, `ADR-048`

## Why

The owner runs one workspace per brand and reviews posts in Draft Studio. In the last batch the owner and the agent dropped to the CLI again and again, because Studio lacks options that the API, MCP and CLI already have. [audit.md](audit.md) lists 39 capabilities; 35 have a Studio gap.

Four problems cost the most time:

1. **Reading.** The Draft Studio side panel grows past the screen, so it scrolls away from the text. A finding or claim does not point to its passage.
2. **Corrections.** **Ask AI to Fix** always uses the paid workspace LLM. It applies the result without a diff, drops manual edits, and stops after 2 AI revisions. No free-form change request exists.
3. **Images.** Drafts carry no image ideas, so every image is planned by hand after Gate 2.
4. **Parity.** Some options exist only outside Studio:
   - brief depth, regeneration and revision;
   - **Skip the rest** (reject the rest) at Gate 1;
   - **Decline** at Gate 2;
   - Campaign research settings and cost estimate;
   - **Run now** overrides;
   - sitemap import (own posts came back as Gate 1 ideas until `macy import-sitemap` ran);
   - draft import and adaptation.

The budget is US$ 11 a month on OpenRouter. Studio must show the cost before it sends anything.

## What Changes

Ordered by owner value. Each group ships as small slices (see [tasks.md](tasks.md)).

1. **Reading layout and passage anchors** (`ADR-048`).
   - The Draft Studio panel stays in view and scrolls on its own. Under `lg` it is a drawer.
   - One anchor model links findings, claims and image slots to the text. Click an item to scroll to its passage and highlight it. Click a marker in the text to open its item.
   - Editorial-review findings show with their severity and quote.
2. **Send to AI for corrections** (`ADR-047`).
   - One dialog serves every promptable action:
     - fix findings;
     - a free-form change request, on the whole draft or on a selected passage;
     - `improve`, `simplify` and `seo_optimize`;
     - adapt to the brand voice;
     - review findings;
     - brief revise and regenerate;
     - image prompts.
   - The user picks a target:
     - **This workspace's AI:** the `llm` integration, checked against the caps and recorded in `usage_ledger`;
     - **Local AI:** a new optional `llm_local` port, served by `ollama` or `openai_compat` on loopback or private addresses only (resolved and checked at save and at call time; metadata and link-local refused), at US$ 0. Public hosts are refused, and there is no fallback to the paid `llm`. the transport is pinned to the checked addresses with no redirects, and a non-loopback private host runs free only with `free_local` (#151);
     - **Open chat:** copy the prompt or pull it over MCP; paste the result back, or send it back over MCP.
   - Draft results come back as a **proposal**. Studio shows a diff. **Accept** saves it as an inline edit, which needs a new check. A proposal never approves, publishes or decides a topic, and it does not use one of the 2 AI revisions.
   - The dialog shows the estimated US$ (from `usage_ledger` history), the remaining monthly budget, and the full prompt.
3. **Image briefs, no generation** (`ADR-048`).
   - The brief outline proposes image ideas. The writer returns `ContentDraft.image_slots[]`:
     - `id`, `anchor`;
     - `purpose`: `hero`, `inline`, `diagram` or `social`;
     - `prompt`, `alt_text`, `aspect_ratio`, `style_notes`;
     - `asset_url`, empty until a real asset exists.
   - Deterministic checks cover alt text, the slot count per format pack, and anchors. The evaluator and the reviewer see the slots.
   - Exports:
     - `markdown_export` writes placeholders;
     - `http_webhook` sends the slots;
     - JSON-LD `image` stays empty until an asset is delivered.
   - In Draft Studio each slot shows in place, with **Copy prompt**, **Asset delivered** and Send to AI. MCP and the CLI can set the asset.
4. **Remaining parity.** Each item has a slice in [tasks.md](tasks.md):
   - Gate 2: **Decline** with a note, a free **Quick check**, **Re-verify claims**, draft cost, publication state;
   - brief panel: view, regenerate at a chosen depth, revise, write a draft;
   - Gate 1: **Brief options and note** on **Approve**, **Skip the rest**, notes;
   - Campaign: research settings and a live monthly estimate;
   - Runs: **Run now** options and **Re-run stage**;
   - published inventory and sitemap import;
   - draft import and adaptation;
   - MCP round trip for the open chat;
   - low-value options.

## Out of Scope

- **Connected Apps UI.** `M18-05` owns `ConnectedApps.tsx` and integration inheritance. Here `llm_local` gets the port, the service and the CLI only.
- **Image generation, upload or storage.** Macy writes image briefs only. **Asset delivered** stores a URL.
- **Operator-only CLI** (`init`, `create-workspace`, `add-owner`, `rotate-key`, `crontab`, `webhooks-deliver`, `purge`, `anonymise-user`, `test-sentry`, `mcp`, `plugins list`, `--stateless`).
- **Live provider price lookups.** The estimate uses local `usage_ledger` history only.
- **Changes to human gates.** AI output never approves at Gate 1 or Gate 2, never publishes, and never decides a topic. The 2-revision cap of the automatic pipeline (`F13` AC3) does not change.
- **Explicit anchors in contracts** (offsets or block IDs). Quote matching comes first, and `ADR-048` names the trigger to revisit.

## Capabilities

### New Capabilities
- None.

### Modified Capabilities
- `admin-ui`: reading layout, passage anchors, Send to AI, proposal diff, cost preview, image slots, and parity screens.
- `writing`: `image_slots` in `ContentDraft`, image ideas in the brief, AI proposals that do not create revisions.
- `quality`: image-slot checks; the evaluator and the reviewer see image slots.
- `publishing`: image placeholders in Markdown export, slots in the webhook payload, JSON-LD `image` from a delivered hero asset.
- `mcp-server`: prompt `macy_ai_action`, tools `macy_propose_draft_edit` and `macy_set_image_asset`.
- `spend`: estimate before an AI action; 1.5 × the estimate is checked against the monthly cap.
- `integrations`: optional `llm_local` port, local and private hosts only.
- `capabilities`: every new service and MCP tool has a role and one owning capability (`ADR-042`).
