# Tasks — #195

## Vertical Slices (`Red → Green → Refactor`)

- [x] **1. OpenSpec Proposal & Validation**
  - Propose `2026-12-21-gsc-keyword-chain` (`keywords` delta).
  - **Verify:** `openspec validate --all --strict --no-interactive`.

- [ ] **2. Slice 1 — `gsc` keyword provider**
  - **Red:** `tests/test_gsc_keywords.py`.
  - **Green:** `engine/integrations/gsc_keywords.py`; `filters` on `GSCAnalyticsSource.query_search_analytics`.
  - **Verify:** `uv run pytest tests/test_gsc_keywords.py`.

- [ ] **3. Slice 2 — `chain` provider and `source`**
  - **Red:** `tests/test_keyword_chain.py`.
  - **Green:** `engine/integrations/keyword_chain.py`; `KeywordData.source` set by the three plugins.
  - **Verify:** `uv run pytest tests/test_keyword_chain.py`.

- [ ] **4. Slice 3 — Per-workspace cache key**
  - **Green:** `engine/seo.py`.
  - **Verify:** `uv run pytest tests/test_keyword_chain.py -k "workspace or cache"`.

- [ ] **5. Slice 4 — Studio keyword list**
  - **Red:** `web/src/__tests__/BriefPanel.test.tsx`.
  - **Green:** `web/src/components/BriefPanel.tsx`, both locale files.
  - **Verify:** `npm --prefix web test -- --run`.

- [ ] **6. Docs**
  - `ADR-049`, `F11`, credentials guide.
  - **Verify:** `uv run python scripts/check_oss_hygiene.py`.
