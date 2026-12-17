# Tasks — `M18-06`

## Vertical Slices (`Red → Green → Refactor`)

Each slice is one PR to `dev`, with a `test(red):` commit (`ADR-043`) and the owner's review. Order follows owner value. **Needs** names the slices that must merge first.

- [x] **0. Scope approval**
  - Merged: LesserWords/Macy#146.
  - Owner approved the scope and the slice order on 2026-12-15; `ADR-047` and `ADR-048` are Accepted. Issues #130–#145 opened, one per slice.
  - **Verify:** `npx --yes @fission-ai/openspec@1.16.0 validate --all --strict --no-interactive`.

### Group 1 — Reading layout and passage anchors

- [x] **S1. Sticky panel and drawer (#130)**
  - Merged: LesserWords/Macy#148.
  - **Red:**
    - `web/src/__tests__/DraftStudioLayout.test.tsx`: the panel has its own scroll region; under `lg`, **Notes (n)** opens a `<dialog>`;
    - J-STUDIO journey `test_j_studio_m18_06_reading_layout`.
  - **Green:** `DraftStudio.tsx`, `index.css`, locales.
  - **Verify:** `npm --prefix web test`; screenshots at 1440, 1024 and 390 px; `axe-core` gate.

- [x] **S2. Passage anchors and review findings (#131)**
  - Merged: LesserWords/Macy#158.
  - **Red:**
    - `web/src/__tests__/anchors.test.ts`: quote, marker, document and not-found cases;
    - `tests/test_m18_06_review_findings_api.py`: `GET /drafts/{id}` returns review findings with severity, route and quote;
    - the contract test for optional `Finding.quote`.
  - **Green:**
    - `web/src/lib/anchors.ts` and its use in `markdown.tsx`;
    - `Finding.quote`, filled by `prompts/review.md` and `prompts/evaluate.md`;
    - a **Findings** tab where item → scroll and highlight, and marker → open item.
  - **Verify:** `npm --prefix web test`; `uv run pytest -k "m18_06 and (anchor or review_findings)"`; `uv run pytest -m eval -k "review or evaluate"` (live, costs money) before merge, because `prompts/review.md` and `prompts/evaluate.md` change.

### Group 2 — Send to AI for corrections

- [x] **S3. Action assembly, preview and open chat (#132)** (no spend). **Needs:** S2 for passage scope. Two PRs, each under the size gate.
  - Merged: S3a LesserWords/Macy#175; S3b LesserWords/Macy#199.
  - **S3a — service and route.**
    - **Red:** `tests/test_m18_06_ai_actions.py`: `build_ai_action` output for `apply_findings`, `change_request`, `improve`, `simplify`, `seo_optimize` and `adapt_brand`; the chat prompt equals `template + Input JSON`; preview estimate from fake `usage_ledger` rows, or `unknown`; RBAC (viewer may preview, may not accept); `tests/test_m18_06_placement.py` for the new services.
    - **Green:** `services.build_ai_action` (draft kinds) with its `ACTION_ROLES` entry and no manifest `services` entry (core); `POST /api/v1/drafts/{id}/ai-actions/preview`; new modes in `prompts/rewrite_draft.md`.
    - **Verify:** `uv run pytest -k "ai_actions or placement"`; `uv run pytest -m eval -k rewrite` (live, costs money) before merge, for the two new modes.
  - **S3b — Studio dialog** (merged in LesserWords/Macy#199).
    - **Red:** `web/src/__tests__/SendToAI.test.tsx`: target choice, prompt preview, copy, paste-back → diff → **Accept** sends `PATCH`.
    - **Green:** `web/src/lib/diff.ts` (line diff, no new dependency); the Send to AI dialog; locales `ai.*`.
    - **Verify:** `npm --prefix web test`.
    - **As built:** the diff lists sourced claims the answer removes (design risk 1). Accept checks `base_body_sha256` on the client only; the server check is S4. The browser journey is `test_j_studio_m18_06_send_to_ai_dialog` (`tests/e2e`). **Not built:** the passage picker for `change_request` (the API accepts `passage`; the dialog sends none). `LesserWords/Macy#200` (S3c) owns it.

- [x] **S4. Integrated target and projected cap check (#133).** **Needs:** S3.
  - Merged: LesserWords/Macy#204. Follow-up: LesserWords/Macy#205 (409 on save race, refuse old revisions, user guide).
  - **Red:**
    - `tests/test_m18_06_ai_actions_integrated.py`: the fake LLM returns a proposal and creates no draft revision; a `usage_ledger` row exists; `BUDGET_CAP_EXCEEDED` when month spend + `estimate × 1.5` reaches the monthly cap; `unknown` or **cost not tracked** needs `confirm_unknown_cost`; an `approved`, `evaluating`, `published` or `declined` draft is refused before any LLM call; accepting sends `base_body_sha256`, a changed body gives a conflict, and `draft.edited` gets `ai_action {kind, target}` and the actor (unverified client metadata, no `proposal_id` until S15);
    - `tests/test_m15_03_draft_studio_api.py`: `edit_draft` with `expected_body_sha256` refuses a stale body;
    - `tests/test_budget.py`: `check_monthly_budget(..., estimated_cost=)`;
    - retarget `test_draft_studio_routes_roundtrip`, `test_viewer_cannot_change_draft` and `test_budget_cap_is_plain_language` in `tests/test_m15_03_draft_studio_api.py`: `/fix` returns `404`, the viewer and budget cases use `/ai-actions`.
  - **Green:** `POST /api/v1/drafts/{id}/ai-actions` with `target=integrated`; `estimated_cost` in `engine/budget.py`; remove `/fix`. Ask AI to Fix moves onto the dialog, so remove `can_ask_ai_fix` (`engine/api/routes_editorial.py:237`, `DraftStudio.tsx`, `DraftStudio.test.tsx`, `UsabilityPolish.test.tsx`) and `studio.fixLimit` / `studio.fixRewrites` in both locales.
  - **Verify:** `uv run pytest -k "ai_actions or budget"`; `npm --prefix web test`.
  - **As built:** the proposal holds only `title`, `meta_description` and `body_md`, the fields **Accept** can save. The accept check covers the body only. `update_draft_payload(expected_body_md=)` repeats the check in the `UPDATE`, so a save between the read and the write also gets `409 DRAFT_CHANGED`. `draft.edited` stores `ai_action {kind, target, unverified: true}`. The browser journey is `test_j_studio_m18_06_integrated_run` (`tests/e2e`).

- [x] **S5. Local target (`llm_local`) (#134).** **Needs:** S4.
  - Merged: LesserWords/Macy#208. Follow-ups: LesserWords/Macy#209 (CLI `integrations set` skips role and URL checks for other ports); LesserWords/Macy#201 (flaky e2e `test_j_pocket_private_llm_host_needs_free_local`).
  - **Red:**
    - the registry test lists `llm_local`;
    - the plugin allow-list accepts `ollama` and `openai_compat` only; `require_local_llm_url` (new helper, after `validate_llm_base_url`; not `safe_http.is_ip_allowed`, whose meaning is the inverse; not `ipaddress.is_private` alone) resolves the host and needs every address loopback or RFC 1918 / ULA, none link-local, unspecified, multicast or metadata. It refuses, for **both** plugins at save, `https://api.openai.com/v1`, `https://openrouter.ai/api/v1`, a hostname that resolves to `169.254.169.254`, and `http://[fd00:ec2::254]`; it runs again in `_resolve_llm_adapter(port="llm_local")` (an `OLLAMA_BASE_URL` default on a public host fails before any call);
    - `target=local` without `llm_local` fails with a validation error: no fallback to `llm` or `OpenRouterLLM()`, no `usage_ledger` row;
    - an `editor` cannot set `llm_local` through the API or the CLI (there is no MCP tool for integrations);
    - `target=local` uses the `llm_local` adapter and records vendor `custom` at US$ 0;
    - the target is disabled with a reason when it is not configured.
  - **Green:** port in `engine/integrations/registry.py`, resolution in `llm._resolve_llm_adapter(port=...)`, CLI `integrations set --port llm_local`.
  - **Verify:** `uv run pytest -k llm_local`. Rebase on `M18-05` if it merged first.
  - **As built:** `require_local_llm_url` is in `engine/integrations/openai_compat.py`; `_resolve_llm_adapter(port="llm_local")` never falls back to `llm`; `run_ai_action` passes no adapter for `local` (the `llm_adapter` test hook applies to `integrated` only). A priced app (`unit_cost_usd` above 0) and a LAN host without `free_local` are refused at save, so Studio only offers a Local AI that can run. The port needs migration `20261216000002_llm_local_port.sql` (the `workspace_integrations` port `CHECK`). `GET /drafts/{id}` returns `has_llm_local`, which Studio uses to enable **Local AI**. The CLI sends `--port llm_local` through `services.save_integration` (admin role, local host check); other ports still use `set_workspace_integration` directly. A local run skips the projected cap check. The browser journey is `test_j_studio_m18_06_local_run`.

- [x] **S6. Gate 2 completion (#135)**
  - Merged: LesserWords/Macy#174.
  - **Red:**
    - **Decline** with a note;
    - `POST /drafts/{id}/check {deterministic_only: true}` makes no LLM call;
    - `POST /drafts/{id}/verify-claims` with preview;
    - draft cost and publication state in `GET /drafts/{id}`;
    - Studio tests.
  - **Green:** routes over `decide_draft`, `evaluate_draft` and `verify_claims`; sticky-bar fields.
  - **Verify:** `uv run pytest -k m18_06_gate2`; `npm --prefix web test`.

### Group 3 — Image briefs

- [x] **S7. Image-slot contract, prompts and checks (#136)**
  - Merged: LesserWords/Macy#166.
  - **Red:**
    - contract tests for `ImageSlot` and `EditorialBrief.image_ideas`;
    - `tests/test_m18_06_image_checks.py`: alt text, count per pack, marker ↔ slot 1:1, aspect ratio, `hero` required;
    - `image_slots` survive rewrite and revision;
    - `config.image_briefs=false` gives no slots.
  - **Green:** `contracts.py`; `prompts/brief.md`, `write_blog.md`, `evaluate.md`, `review.md`, `rewrite_draft.md`; `packs/formats/*/format.yaml`; `engine/quality/checks.py`.
  - **Verify:** `uv run pytest -k image`; record writer token deltas on the fake-LLM fixture.
  - Run `pytest -m eval -k image` before the first live batch.

- [x] **S8. Image slots in Studio, export, MCP and CLI (#137).** **Needs:** S2, S7; S3 for Send to AI. Two PRs, each under the size gate.
  - Merged: S8a LesserWords/Macy#202; S8b LesserWords/Macy#210.
  - **S8a — service, export, MCP and CLI.**
    - **Red:**
      - `markdown_export`: placeholder, or `![alt](url)` once delivered; injection cases (`-->`, `](`, `)` and spaces in URLs);
      - the webhook payload has `image_slots`; JSON-LD `image` only from a delivered `hero`;
      - `services.update_image_slot`: `https` and public host only; latest revision only; `WHERE status = <status read>`; event with the actor; `asset_url` allowed in `EDITABLE_DRAFT_STATUSES` and `approved` and keeps Gate 2 state; `alt_text` or `prompt` only in `EDITABLE_DRAFT_STATUSES`, back to `draft`; `evaluating`, `published` and `declined` refused; `PATCH /drafts/{id}` cannot change slots;
      - concurrency: the slot update uses `jsonb_set` and `edit_draft` uses `payload || changes`, so a slot change and a body edit both survive (`test_slot_and_body_edits_both_survive`);
      - an `image_prompt` result is accepted through `update_image_slot(prompt=…)` (`test_image_prompt_accept_uses_slot_rules`);
      - a viewer is refused on `PUT /drafts/{id}/image-slots/{slot}` and `macy_set_image_asset`;
      - MCP `macy_set_image_asset`, CLI `macy image-asset`.
    - **Green:** the service, route, tool and command; `schema.py`, `markdown_export.py`; an `ACTION_ROLES` entry (no manifest `services` entry: core); `macy_set_image_asset` in `core-compliance` `mcp_tools`.
    - **Verify:** `uv run pytest -k "image and (export or mcp or api)"`.
  - **S8b — Studio.**
    - **Red:** Studio **Images** tab, slot in place, **Copy prompt**, **Asset delivered**.
    - **Green:** Studio; locales `images.*`.
    - **Verify:** `npm --prefix web test`.
    - **As built:** `web/src/components/ImageSlots.tsx`; the hero shows under the title, a marked slot at its marker, and the **Images** tab lists the rest (a slot with no marker says **Not found in the text**). A delivered asset shows as a link. **Not built:** Send to AI for an image prompt (`image_prompt` kind): moved to LesserWords/Macy#211 (S8c). The browser journey is `test_j_studio_m18_06_image_slots`.

### Group 4 — Remaining parity

- [x] **S9. Brief panel (#138).** **Needs:** S4 for cost preview.
  - Merged: LesserWords/Macy#206.
  - **As built:** routes `GET /ideas/{id}/brief`, `POST /briefs/{id}/ai-actions[/preview]` and `POST /briefs/{id}/write` (`preview: true` returns the estimate). Brief runs are `integrated` only until S5. `write_brief_draft` writes the draft and leaves the quality check to Studio. The panel is the **Brief** tab of Draft Studio (`GET /drafts/{id}` returns `brief`); approved ideas leave the Ideas list, so Draft Studio is where a brief is reached. **Deviations:** (a) the preview `prompt_text` is built from the documents the brief cites only and is labelled an estimate (`prompt_is_estimate`); an integrated run calls `_execute_generate_brief`, which searches and reads evidence again with its own prompt. The local target (S5) needs one shared assembly for briefs. (b) the write estimate counts the write template and the brief JSON only; the writer also sends the brand, industry, format and evidence context, so the real cost can be higher. (c) brief and write actions are metered on the idea's run, so that run's `run_cap_usd` also refuses them before any call. (d) `preview_write_draft` and `write_brief_draft` refuse when the idea has used all draft versions (`MAX_DRAFT_REVISION`). (e) the new brief version is written best-effort: two editors who regenerate at once each add a version, and the latest wins.
  - **Red:** `GET /ideas/{id}/brief`; regenerate (`force_regenerate`, depth); revise with notes; `POST /briefs/{id}/write`; CLI `brief --force`; `build_brief_ai_action` and `run_brief_ai_action` are `editorial-pipeline` services and fail with `CapabilityDisabled` on the API when it is off, as do CLI `brief --force` and MCP `macy_get_editorial_brief` (no MCP tool is added for brief AI actions); `build_ai_action` rejects brief kinds.
  - **Green:** routes, panel, Send to AI kinds `regenerate_brief` and `revise_brief`.
  - **Verify:** `uv run pytest -k m18_06_brief`.
- [x] **S10. Gate 1 options (#139).**
  - Merged: LesserWords/Macy#154, #160.
  - **Red:** `decide` accepts `brief_options` (`research_depth`, `format_slug`, `funnel_stage`) and `note`; **Skip the rest** (reject the rest) calls `bulk_reject_topics(run_id=<current run>)` after a confirm that names the count, writes one event per idea with the actor, and leaves ideas of other runs unchanged.
  - **Green:** `routes_editorial.py`, `ContentIdeas.tsx`.
  - **Verify:** `uv run pytest -k m18_06_gate1`; `npm --prefix web test`.
- [x] **S11. Campaign research settings and estimate (#140).**
  - Merged: LesserWords/Macy#155.
  - **Red:** `GET /campaign/estimate` equals `estimate_monthly_cost`; the form saves `candidate_themes_count`, `research_depth`, `auto_widen_window`, `locale`, `market`, `image_briefs` and the advanced keys.
  - **Green:** route, `CampaignSettings.tsx`.
  - **Verify:** `uv run pytest -k m18_06_campaign`; `npm --prefix web test`.
- [x] **S12. Run options and re-run stage (#141).**
  - Merged: LesserWords/Macy#167.
  - **Red:** `POST /runs` with `candidate_themes_count`, `research_depth` and `window_days` writes a `run.overrides` event that the worker applies (as built: the existing `run.config_snapshot` event, already read by research, scoring and briefs; `window_days` sets the run window); `POST /runs/{id}/rerun {stage}`; roles: `editor` and above run and re-run, a `viewer` gets `PERMISSION_DENIED`; `rerun_stage` sits in `editorial-pipeline` and fails with `CapabilityDisabled` when it is off.
  - **Green:** `routes_editorial.py`, `pipeline.py`, `Runs.tsx`.
  - **Verify:** `uv run pytest -k m18_06_runs`.
- [x] **S13. Published inventory and sitemap import (#142).**
  - Merged: LesserWords/Macy#157.
  - **Red:** `GET /publications`; `POST /admin/publications/import-sitemap {url, fetch_titles}` is admin only; the route always calls `import_sitemap(..., is_production=True)` and never forwards a client value, so `http://169.254.169.254/…` and `http://10.0.0.5/…` are refused before any fetch; the Home readiness step.
  - **Green:** routes, Settings › Published posts.
  - **Verify:** `uv run pytest -k m18_06_sitemap`.
- [x] **S14. Import and adapt draft (#143).**
  - Merged: LesserWords/Macy#168.
  - **Red:** `POST /drafts/import` (`body_md`, brief optional, format, `deterministic_only` default `true`); `POST /drafts/import {adapt: true}` maps to `adapt_draft_for_workspace`.
  - **Green:** routes, Drafts › **Import draft**.
  - **Verify:** `uv run pytest -k m18_06_import`.
- [x] **S15. MCP round trip for the open chat (#144).** **Needs:** S3.
  - Merged: LesserWords/Macy#203. Follow-up: LesserWords/Macy#207 (stale check parity, refuse proposals on locked drafts).
  - **Red:** prompt `macy_ai_action` renders the same text as the preview; `macy_propose_draft_edit(workspace_id, draft_id, base_revision, base_body_sha256, body_md, title?, meta_description?, note?)` stores a proposal (new table `ai_proposals`, composite tenant FK); a viewer is refused on propose and on discard; the Studio inbox accepts or discards it; accepting a stale proposal needs a matching `base_body_sha256` or `confirm_stale: true`; `macy_propose_draft_edit` goes in `core-compliance` `mcp_tools`, and the services get `ACTION_ROLES` entries only; accepting a proposal of another workspace or draft fails as not found; `draft.edited` carries `proposal_id`; a proposal is accepted at most once; `purge` and `anonymise-user` cover `ai_proposals`; `test_tenant_scoping.py`.
  - **Green:** `engine/mcp/prompts.py`, `tools_editorial.py`; a migration in `db/migrations/` with the matching `db/schema.sql` diff, grants for the app role, and squawk-clean DDL (new table only, no table rewrite); `purge_expired_data` and `anonymise_user_record` in `engine/db.py`; Studio inbox; `docs/MCP.md`.
  - **Verify:** `uv run pytest -k "ai_proposals or macy_ai_action"`; `uv run pytest tests/test_tenant_scoping.py`.
- [x] **S16. Low-value parity (#145).** Publish mode and destination, SEO advanced options, **Check all** sources, brand fields. One PR per item if each is under the size gate.
  - Merged: LesserWords/Macy#173.
  - **Verify:** `npm --prefix web test`; `uv run pytest -k m18_06_misc`.

- [x] **17. Docs and Universal Quality Gate** (in every slice)
  - Done in every slice. Process follow-ups from the run: LesserWords/Macy#212 (`red_evidence` rejects raising-stub red tests), LesserWords/Macy#213 (`check_traceability` per ticked slice), LesserWords/Macy#215 (`e2e-live` placeholder host); runbook: LesserWords/Macy#214.
  - Update `F15`, `F19`, `F21`, `docs/MCP.md`, the developer guide and the roadmap row.
  - Every new service gets an `ACTION_ROLES` entry and a row in `tests/test_m18_06_placement.py`; only `editorial-pipeline` services go in a manifest `services` list (design placement table).
  - **Verify:** `sh scripts/check.sh`.
