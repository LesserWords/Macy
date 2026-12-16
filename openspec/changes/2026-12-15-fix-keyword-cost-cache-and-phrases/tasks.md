# Tasks — Keyword cost, cache key and phrases

## Vertical Slices (`Red → Green → Refactor`)

- [x] **1. OpenSpec proposal and validation**
  - Propose `2026-12-15-fix-keyword-cost-cache-and-phrases` (`spend`, `keywords`, `scoring` deltas); amend `ADR-016` and the defects section of `ADR-049`.
  - **Verify:** `npx --yes @fission-ai/openspec@1.16.0 validate --all --strict --no-interactive`.

- [x] **2. Slice 1 — Price per task, capped per task**
  - **Red:** `tests/test_keyword_defects.py` fails on: default price, zero price refused, 5 terms billed once, run cap against the task price, 1,001 terms split into two capped tasks.
  - **Green:** `unit_cost_usd` per task (`gt=0`), task loop in `DataForSEOKeywordProvider.lookup`.
  - **Verify:** `uv run pytest tests/test_keyword_defects.py tests/test_seo.py`.

- [x] **3. Slice 2 — Pre-score through the cache, ledger and caps**
  - **Red:** pre-score is ledgered, cached on a second run, stops at the run cap, and an estimate flags the trend score.
  - **Green:** `_lookup_prescore_keyword_data` uses `seo.keywords_for`; the lookup moves inside the cap handler.
  - **Verify:** `uv run pytest tests/test_keyword_defects.py tests/test_m12_01_theme_pool_discovery.py`.

- [x] **4. Slice 3 — Cache key and phrases**
  - **Red:** autocomplete cached under `autocomplete`; `related_queries` returned, cached and stored on the brief.
  - **Green:** `seo.provider_name_for`; `KeywordData.related_queries`; `prompts/brief.md`.
  - **Verify:** `uv run pytest tests/test_keyword_defects.py tests/test_brief.py tests/test_autocomplete_keywords.py`.

- [x] **5. Slice 4 — Review findings (stored price, polluted cache, DB errors)**
  - **Red:** migration tests, `psycopg` error in pre-score.
  - **Green:** `20261215000003_dataforseo_task_price.sql`; `except (*llm.STOP_RUN_ERRORS, psycopg.Error)`; cached plugin-name map.
  - **Verify:** `uv run pytest tests/test_keyword_defects.py`.

- [x] **6. Review rounds (security review, `macy-code-reviewer`)**
  - **Red:** custom endpoint cache key, phrase bounds, failed-task ledger, foreign run, monthly cap, placeholder cache; then links in phrases, price floor, soft failures, 32-char hash, derived key, full dataforseo purge.
  - **Green:** endpoint hash in `provider_name_for`, `_clean_phrase`, `_send_task`, `task_cost_usd`, `cacheable`, migration `DELETE`.
  - **Verify:** `uv run pytest tests/test_keyword_defects.py` (CI has the database).

- [x] **7. Quality gate and review**
  - **Verify:** `sh scripts/check.sh`; `macy-code-reviewer` verdict in the PR body.
