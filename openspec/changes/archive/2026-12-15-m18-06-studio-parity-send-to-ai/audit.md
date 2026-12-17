# Parity Audit — API / MCP / CLI vs Studio

> **Reference:** [proposal](proposal.md) · [design](design.md) · [tasks](tasks.md) · [ADR-047](../../../../docs/adr/ADR-047-send-to-ai-proposals-and-targets.md) · [ADR-048](../../../../docs/adr/ADR-048-passage-anchors-and-image-slots.md)

Audit of `origin/dev` at `5fc95fa` (2026-12-15).

## Sources read

| Surface | Files |
|---|---|
| API | `engine/api/routes_*.py` |
| MCP | `engine/mcp/tools_*.py`, `prompts.py`, `resources.py`, `docs/MCP.md` |
| CLI | `engine/cli.py` |
| Studio | `web/src/App.tsx` (makes every API call), `pages/**`, `components/**` |

## Legend

- **Studio:** — = absent; ◐ = partial; ✓ = parity.
- **Slice:** the slice in [tasks.md](tasks.md).
- **New API:** every Studio gap needs a REST endpoint first, because Studio calls only `/api/v1`.

## Table

| # | Capability | API | MCP | CLI | Studio today | Proposed UI | Slice |
|---|---|---|---|---|---|---|---|
| 1 | Content locale and market | `PUT /admin/campaign` (`locale`, `market`) | — | — | — (form passes values through or derives them from UI language, `CampaignSettings.tsx:145`) | Campaign › Content: locale select (`pt-BR`/`en-US`), market input | S11 |
| 2 | Candidate themes per run (5–30) | `config.candidate_themes_count` | `macy_research_topic(max_themes)` | `run-week --themes` | — | Campaign › Research: number 5–30 | S11 |
| 3 | Research depth (`shallow`/`standard`/`deep`) | `config.research_depth` | `research_depth` on research and brief tools | `run-week --depth`, `brief --depth` | — | Campaign › Research: segmented select | S11 |
| 4 | Auto-widen lookback window | `config.auto_widen_window` | — | — (only `--window-days`) | — | Campaign › Research: switch | S11 |
| 5 | Max items per source, pillars, goal, CTA intensity | `config.max_per_source`, `pillars`, `goal`, `cta_intensity_limits` | — | — | ◐ (strategy preset sets `scoring_weights` only) | Campaign › Advanced (collapsed) | S11 |
| 6 | Estimated monthly cost | — (`services.estimate_monthly_cost` has no route) | — | — | — | Live estimate under the form; new `GET /api/v1/campaign/estimate` | S11 |
| 7 | Run overrides: themes, depth, window days | `POST /runs` takes `workspace_id` only | `macy_research_topic(window_days, max_themes, research_depth)` | `run-week --themes --depth --window-days` | — | **Run now ▾ Options** popover; optional fields on `POST /runs` | S12 |
| 8 | Re-run a stage or research record | — | — | `run-stage <id> --stage` | — | Runs row: **Re-run stage** on failed runs | S12 |
| 9 | Gate 1 decision note | `decide {note}` | `note` | `--note` | — | Optional note on Skip | S10 |
| 10 | Brief options on approval (depth, format, funnel) | — (approval writes a default brief) | `macy_get_editorial_brief(research_depth, format_slug, funnel_stage)` | `brief --depth --format-slug --funnel-stage` | — | **Brief options and note** → **Approve with options**: depth (campaign default), format, funnel | S10 |
| 11 | Reject the remaining ideas | per-item `decide` | per-item | per-item | ◐ (ticked cards only) | **Skip the rest (n)** with a confirm dialog | S10 |
| 12 | View a brief | — | `macy_get_editorial_brief` | `brief` | — | Brief panel on approved ideas and in Draft Studio | S9 |
| 13 | Regenerate a brief at a chosen depth | — | `force_regenerate` + `research_depth` | — (`brief` reuses the stored brief unless format or funnel differ) | — | Brief panel › **Regenerate** (depth) through Send to AI; add `brief --force` | S9 |
| 14 | Revise a brief with notes | — (`services.revise_brief` runs only in the pipeline) | — | — | — | Brief panel › **Revise** with notes through Send to AI | S9 |
| 15 | Write a draft from a brief | — (pipeline `write` stage) | `macy_generate_draft` | `write --brief-id` | — | Brief panel › **Write draft** with cost preview | S9 |
| 16 | Gate 2 decline and note | `decide {decision, note}` | `macy_decide_draft` | `decide-draft --decision decline --note` | — (Approve only) | **Decline** with note | S6 |
| 17 | Ask AI to fix findings | `POST /drafts/{id}/fix` | — | — | ◐ (applies the result, no diff, drops manual edits, 2-revision cap) | Send to AI › fix → proposal diff → **Accept** | S3–S4 |
| 18 | Free-form change request (whole draft or one passage) | — | — | — | — | Send to AI › **Change request**, optionally scoped to a selected passage | S3 (whole draft); passage picker: #200 |
| 19 | Rewrite modes `improve`, `simplify`, `seo_optimize` | — (`engine/production/rewrite.py` only) | — | — | — | Send to AI › mode | S3 |
| 20 | Adapt to brand voice | — | `macy_adapt_draft` | `adapt-draft` | — | Send to AI › **Adapt to brand**; Import › adapt | S3, S14 |
| 21 | Import an external draft | — | `macy_import_draft` | `import-draft` | — | Drafts › **Import draft** (paste or `.md`, brief optional, format) | S14 |
| 22 | Editorial-review findings | ◐ (`GET /drafts/{id}` returns verdict and notes only) | `macy://drafts/{id}/claims` returns the bundle | — | ◐ (notes only, verdict hidden) | Findings tab: severity, quote, route; linked to text; Send to AI per finding | S2 |
| 23 | Link findings and claims to their passage | — | — | — | ◐ (claims marked by text match, `markdown.tsx:38`) | Shared passage anchors: click item → scroll and highlight; click marker → open item | S2 |
| 24 | Inspector fits the viewport | — | — | — | — (`aside` is `lg:sticky` with no max height, `DraftStudio.tsx:214`) | Sticky panel with its own scroll; drawer under `lg` | S1 |
| 25 | Quick check, free (deterministic only) | — (`/check` always runs the LLM rubric) | `deterministic_only` | `evaluate --deterministic-only` | — | **Quick check (free)** next to **Full check** (no estimate on the button) | S6 |
| 26 | Re-verify claims | — | `macy_verify_claims` | — | — (Fact Check is read-only) | Facts tab › **Re-verify** with cost preview | S6 |
| 27 | Draft and run cost | ◐ (run cost in `/runs`) | resource includes run cost | — | ◐ (Runs table only) | Cost of this draft in the sticky bar | S6 |
| 28 | Publication state | `GET /drafts/{id}` returns `publication` | — | — | — (never rendered) | Published URL and date in the sticky bar | S6 |
| 29 | Image ideas, prompts and placement | — | — | — | — | Image slots in place, **Copy prompt**, **Asset delivered** (new) | S7–S8 |
| 30 | Published inventory and sitemap import | — | — | `import-sitemap --fetch-titles` | — | Settings › **Published posts**: list, import, counts; readiness step | S13 |
| 31 | Publish mode and destination | — | `mode`, `destination` | `publish --channel` | — | Publish dialog: CMS draft or live, when the publisher supports it | S16 |
| 32 | SEO audit options | `check_external`, `max_pages` | `plan` | `audit` flags | — (URL only) | SEO › Advanced: external links, max pages | S16 |
| 33 | Verify sources | — | — | `verify-sources` | — | Sources › **Check all** | S16 |
| 34 | Brand fields: name, persona, domain, prohibited claims, CTA rules | `PUT /admin/brand {profile}` | brand resource (read) | `seed-brand` | ◐ (voice, positioning, banned words, YAML) | Brand form fields | S16 |
| 35 | AI round trip with an open chat over MCP | — | `macy_editorial_review` prompt only | — | — | Prompt `macy_ai_action` + tool `macy_propose_draft_edit` + Studio inbox | S15 |
| 36 | Integrations, presets, stage models | ✓ | — | `integrations set/preset` | ✓ (`stage_models` CLI only) | Out of scope: `M18-05` owns Connected Apps | — |
| 37 | Research ingest from an agent | — | `macy_ingest_research_documents` | — | — | No UI by design (Agent-Driven Mode) | — |
| 38 | Operator commands: `init`, `create-workspace`, `add-owner`, `rotate-key`, `crontab`, `webhooks-deliver`, `purge`, `anonymise-user`, `test-sentry`, `mcp`, `plugins list` | — | — | ✓ | — | No UI by design (Tier 0 and operator tools) | — |
| 39 | Role-aware actions | server enforces | server enforces | owner | ◐ (Studio shows Approve, Fix and Publish to viewers; the server refuses) | Disable with reason for every new action, by role | all |

**Totals:** 39 rows. 3 rows have no UI by design (36–38), and 1 row (39) applies to every slice. That leaves 35 rows with a Studio gap: 28 absent and 7 partial.

## Notes

- **`brief` CLI reuses the stored brief.** It regenerates only when the format or the funnel differs (`_brief_needs_regeneration`, `services.py:7082`). It has no `--force` flag, while MCP has `force_regenerate`.
- **`/check` always runs the paid rubric.** Every **Check again** spends money. The free deterministic path exists in the CLI and MCP only.
- **Ask AI to Fix reloads the draft** (`App.tsx:336-362`). The rewrite starts from the brief, so manual edits are lost.
- **The review `Finding` has no quote field** (`contracts.py:438`). Any quote sits inside `detail`.
- **`usage_ledger` holds input and output tokens and the cost per call.** The cost estimate can use these rows with no network call.
