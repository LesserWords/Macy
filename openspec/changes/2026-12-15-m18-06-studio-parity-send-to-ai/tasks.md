# Tasks — `M18-06`

## Vertical Slices (`Red → Green → Refactor`)

Each slice is one PR to `dev`, with a `test(red):` commit (`ADR-043`) and the owner's review. Order follows owner value. **Needs** names the slices that must merge first.

- [ ] **0. Scope approval**
  - Owner approved the scope and the slice order on 2026-12-15; `ADR-047` and `ADR-048` are Accepted. Issues #130–#145 opened, one per slice.
  - Leave this box unticked until S1 adds its tests: one ticked task makes `check_traceability.py` require every scenario test to exist.
  - **Verify:** `npx --yes @fission-ai/openspec@1.16.0 validate --all --strict --no-interactive`.

### Group 1 — Reading layout and passage anchors

- [ ] **S1. Sticky panel and drawer (#130)**
  - **Red:**
    - `web/src/__tests__/DraftStudioLayout.test.tsx`: the panel has its own scroll region; under `lg`, **Notes (n)** opens a `<dialog>`;
    - J-STUDIO journey `test_j_studio_m18_06_reading_layout`.
  - **Green:** `DraftStudio.tsx`, `index.css`, locales.
  - **Verify:** `npm --prefix web test`; screenshots at 1440, 1024 and 390 px; `axe-core` gate.

- [ ] **S2. Passage anchors and review findings (#131)**
  - **Red:**
    - `web/src/__tests__/anchors.test.ts`: quote, marker, document and not-found cases;
    - `tests/test_m18_06_review_findings_api.py`: `GET /drafts/{id}` returns review findings with severity, route and quote;
    - the contract test for optional `Finding.quote`.
  - **Green:**
    - `web/src/lib/anchors.ts` and its use in `markdown.tsx`;
    - `Finding.quote`, filled by `prompts/review.md` and `prompts/evaluate.md`;
    - a **Findings** tab where item → scroll and highlight, and marker → open item.
  - **Verify:** `npm --prefix web test`; `uv run pytest -k "m18_06 and (anchor or review_findings)"`.

### Group 2 — Send to AI for corrections

- [ ] **S3. Action assembly, preview and open chat (#132)** (no spend). **Needs:** S2 for passage scope.
  - **Red:**
    - `tests/test_m18_06_ai_actions.py`: `build_ai_action` output for `apply_findings`, `change_request`, `improve`, `simplify`, `seo_optimize` and `adapt_brand`; the chat prompt equals `template + Input JSON`; preview estimate from fake `usage_ledger` rows, or `unknown`; RBAC (viewer may preview, may not accept);
    - `web/src/__tests__/SendToAI.test.tsx`: target choice, prompt preview, copy, paste-back → diff → **Accept** sends `PATCH`.
  - **Green:**
    - `POST /api/v1/drafts/{id}/ai-actions/preview`;
    - new modes in `prompts/rewrite_draft.md`;
    - `web/src/lib/diff.ts` (line diff, no new dependency);
    - the Send to AI dialog; locales `ai.*`.
  - **Verify:** `uv run pytest -k ai_actions`; `npm --prefix web test`.

- [ ] **S4. Integrated target and cap reservation (#133).** **Needs:** S3.
  - **Red:**
    - `tests/test_m18_06_ai_actions_integrated.py`: the fake LLM returns a proposal and creates no draft revision; a `usage_ledger` row exists; `BUDGET_CAP_EXCEEDED` when `estimate × 1.5` passes the cap; `unknown` needs `confirm_unknown_cost`;
    - removal of `/fix` in `tests/test_studio_api*.py`.
  - **Green:** `POST /api/v1/drafts/{id}/ai-actions` with `target=integrated`. Ask AI to Fix moves onto the dialog.
  - **Verify:** `uv run pytest -k "ai_actions or budget"`; `npm --prefix web test`.

- [ ] **S5. Local target (`llm_local`) (#134).** **Needs:** S4.
  - **Red:**
    - the registry test lists `llm_local`;
    - the plugin allow-list accepts `ollama` and `openai_compat` only;
    - `target=local` uses the `llm_local` adapter and records vendor `custom` at US$ 0;
    - the target is disabled with a reason when it is not configured.
  - **Green:** port in `engine/integrations/registry.py`, resolution in `llm._resolve_llm_adapter(port=...)`, CLI `integrations set --port llm_local`.
  - **Verify:** `uv run pytest -k llm_local`. Rebase on `M18-05` if it merged first.

- [ ] **S6. Gate 2 completion (#135)**
  - **Red:**
    - **Decline** with a note;
    - `POST /drafts/{id}/check {deterministic_only: true}` makes no LLM call;
    - `POST /drafts/{id}/verify-claims` with preview;
    - draft cost and publication state in `GET /drafts/{id}`;
    - Studio tests.
  - **Green:** routes over `decide_draft`, `evaluate_draft` and `verify_claims`; sticky-bar fields.
  - **Verify:** `uv run pytest -k m18_06_gate2`; `npm --prefix web test`.

### Group 3 — Image briefs

- [ ] **S7. Image-slot contract, prompts and checks (#136)**
  - **Red:**
    - contract tests for `ImageSlot` and `EditorialBrief.image_ideas`;
    - `tests/test_m18_06_image_checks.py`: alt text, count per pack, marker ↔ slot 1:1, aspect ratio, `hero` required;
    - `image_slots` survive rewrite and revision;
    - `config.image_briefs=false` gives no slots.
  - **Green:** `contracts.py`; `prompts/brief.md`, `write_blog.md`, `evaluate.md`, `review.md`, `rewrite_draft.md`; `packs/formats/*/format.yaml`; `engine/quality/checks.py`.
  - **Verify:** `uv run pytest -k image`; record writer token deltas on the fake-LLM fixture.
  - Run `pytest -m eval -k image` before the first live batch.

- [ ] **S8. Image slots in Studio, export, MCP and CLI (#137).** **Needs:** S2, S7; S3 for Send to AI.
  - **Red:**
    - `markdown_export`: placeholder, or `![alt](url)` once delivered;
    - the webhook payload has `image_slots`;
    - JSON-LD `image` is set only from a delivered `hero`;
    - `PUT /drafts/{id}/image-slots/{slot}` accepts `https` only and keeps Gate 2 state;
    - MCP `macy_set_image_asset`, CLI `macy image-asset`;
    - Studio **Images** tab, slot in place, **Copy prompt**, **Asset delivered**.
  - **Green:** the routes, the tool and the command above; `schema.py`, `markdown_export.py`; Studio; locales `images.*`.
  - **Verify:** `uv run pytest -k "image and (export or mcp or api)"`; `npm --prefix web test`.

### Group 4 — Remaining parity

- [ ] **S9. Brief panel (#138).** **Needs:** S4 for cost preview.
  - **Red:** `GET /ideas/{id}/brief`; regenerate (`force_regenerate`, depth); revise with notes; `POST /briefs/{id}/write`; CLI `brief --force`.
  - **Green:** routes, panel, Send to AI kinds `regenerate_brief` and `revise_brief`.
  - **Verify:** `uv run pytest -k m18_06_brief`.
- [ ] **S10. Gate 1 options (#139).**
  - **Red:** `decide` accepts `brief_options` (`research_depth`, `format_slug`, `funnel_stage`) and `note`; **Reject the rest** skips every idea still awaiting a decision, after a confirm that names the count.
  - **Green:** `routes_editorial.py`, `ContentIdeas.tsx`.
  - **Verify:** `uv run pytest -k m18_06_gate1`; `npm --prefix web test`.
- [ ] **S11. Campaign research settings and estimate (#140).**
  - **Red:** `GET /campaign/estimate` equals `estimate_monthly_cost`; the form saves `candidate_themes_count`, `research_depth`, `auto_widen_window`, `locale`, `market`, `image_briefs` and the advanced keys.
  - **Green:** route, `CampaignSettings.tsx`.
  - **Verify:** `uv run pytest -k m18_06_campaign`; `npm --prefix web test`.
- [ ] **S12. Run options and re-run stage (#141).**
  - **Red:** `POST /runs` with `candidate_themes_count`, `research_depth` and `window_days` writes a `run.overrides` event that the worker applies; `POST /runs/{id}/rerun {stage}`.
  - **Green:** `routes_editorial.py`, `pipeline.py`, `Runs.tsx`.
  - **Verify:** `uv run pytest -k m18_06_runs`.
- [ ] **S13. Published inventory and sitemap import (#142).**
  - **Red:** `GET /publications`; `POST /admin/publications/import-sitemap {url, fetch_titles}` is admin only and SSRF-validated; the Home readiness step.
  - **Green:** routes, Settings › Published posts.
  - **Verify:** `uv run pytest -k m18_06_sitemap`.
- [ ] **S14. Import and adapt draft (#143).**
  - **Red:** `POST /drafts/import` (`body_md`, brief optional, format, `deterministic_only` default `true`); `POST /drafts/import {adapt: true}` maps to `adapt_draft_for_workspace`.
  - **Green:** routes, Drafts › **Import draft**.
  - **Verify:** `uv run pytest -k m18_06_import`.
- [ ] **S15. MCP round trip for the open chat (#144).** **Needs:** S3.
  - **Red:** prompt `macy_ai_action` renders the same text as the preview; `macy_propose_draft_edit` stores a proposal (new table `ai_proposals`, composite tenant FK); the Studio inbox accepts or discards it; `test_tenant_scoping.py`.
  - **Green:** `engine/mcp/prompts.py`, `tools_editorial.py`, a migration, Studio inbox, `docs/MCP.md`.
  - **Verify:** `uv run pytest -k "ai_proposals or macy_ai_action"`; `uv run pytest tests/test_tenant_scoping.py`.
- [ ] **S16. Low-value parity (#145).** Publish mode and destination, SEO advanced options, **Check all** sources, brand fields. One PR per item if each is under the size gate.
  - **Verify:** `npm --prefix web test`; `uv run pytest -k m18_06_misc`.

- [ ] **17. Docs and Universal Quality Gate** (in every slice)
  - Update `F15`, `F19`, `F21`, `docs/MCP.md`, the developer guide and the roadmap row.
  - **Verify:** `sh scripts/check.sh`.
