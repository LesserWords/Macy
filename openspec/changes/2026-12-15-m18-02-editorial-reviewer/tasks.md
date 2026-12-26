# Tasks — `M18-02`

## Vertical Slices (`Red → Green → Refactor`)

- [x] **1. OpenSpec Proposal & Validation**
  - Propose `2026-12-15-m18-02-editorial-reviewer` (`quality` delta).
  - **Verify:** `openspec validate --all --strict --no-interactive`.

- [x] **2. Slice 1 — Sameness check**
  - **Red:** `tests/test_m18_02_sameness.py` covers shape match, opening, headings and closing thresholds, plus the varied-drafts case.
  - **Green:** add `engine/quality/sameness.py` with the thresholds as constants.
  - **Verify:** `uv run pytest tests/test_m18_02_sameness.py`.

- [x] **3. Slice 2 — `review_reports` and tenant scoping**
  - **Red:** the migration test fails, and the tenant-scoping test fails for `review_reports`.
  - **Green:** add the migration and the `db` helpers.
  - **Verify:** `uv run pytest tests/test_tenant_scoping.py -k review`.

- [x] **4. Slice 3 — Review stage and routing**
  - **Red:** contract tests with the fake LLM fail on:
    - the `write`, `brief` and note routes;
    - the shared cap;
    - the `usage_ledger` stage `review`;
    - isolation from the writer prompt.
  - **Green:** add `prompts/review.md`, `engine/quality/review.py` (`ReviewReport`), `review` in `LLM_STAGES`, and hooks in `evaluate_and_route_draft`.
  - **Verify:** `uv run pytest -k review`.

- [x] **5. Slice 4 — SERP digest**
  - **Red:** tests fail on these cases:
    - the digest built from fake `news_search` and `extractor`, top 3, truncated;
    - the 7-day cache;
    - the digest skipped with no plugin.
  - **Green:** add the digest builder.
  - **Verify:** `uv run pytest -k serp_digest`.

- [x] **6. Slice 5 — Gate 2 display**
  - **Red:** the Studio API test expects the `review` block (verdict, `human_input_notes`) in the draft detail.
  - **Green:** add the API field and the Studio panel.
  - **Verify:** `uv run pytest -k gate2_review`, then the web tests.

- [ ] **7. Slice 6 — Calibration (opt-in)**
  - Add `pytest -m eval` cases: grounded drafts pass; invented-testimonial and generic drafts fail.
  - **Verify:** `uv run pytest -m eval -k review`.
  - Open: needs an OpenRouter key and real drafts; run before the first live batch.

- [x] **8. Docs & Universal Quality Gate**
  - Update `F14`, `F15`, the README pipeline diagram, the developer guide and the roadmap.
  - **Verify:** `sh scripts/check.sh`.
