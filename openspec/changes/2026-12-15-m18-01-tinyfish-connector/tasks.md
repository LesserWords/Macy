# Tasks — `M18-01`

## Vertical Slices (`Red → Green → Refactor`)

- [x] **1. OpenSpec Proposal & Validation**
  - Propose `2026-12-15-m18-01-tinyfish-connector` (`research` and `integrations` deltas).
  - **Verify:** `openspec validate --all --strict --no-interactive`.

- [x] **2. Slice 1 — TinySearch plugin**
  - **Red:** `tests/test_tinyfish.py`, using recorded HTTP, fails on:
    - locale mapping;
    - `include_domains` and `after_date`;
    - the `ResearchRecord` mapping;
    - the ledger row;
    - `UnsupportedLocale`.
  - **Green:** `engine/integrations/tinyfish.py` (`TinyFishNewsSearch`), and the `tinyfish` entry point in `pyproject.toml`.
  - **Verify:** `uv run pytest tests/test_tinyfish.py`.

- [x] **3. Slice 2 — Errors and rate limits**
  - **Red:** tests fail on these cases:
    - `401`;
    - `402`;
    - `429` with `free_allowance_exhausted` (no retry);
    - `429` with `Retry-After` (one retry);
    - `503` (one retry);
    - no secret in the error text.
  - **Green:** add error mapping and a single retry.
  - **Verify:** `uv run pytest tests/test_tinyfish.py`.

- [x] **4. Slice 3 — TinyFetch extractor**
  - **Red:** `tests/test_tinyfish_fetch.py`, using recorded HTTP, fails on the markdown-to-record mapping, `errors[]` (`bot_blocked`), date resolution and the per-URL ledger.
  - **Green:** add `TinyFishFetchExtractor` and the `tinyfish_fetch` entry point under `macy.extractor`.
  - **Verify:** `uv run pytest tests/test_tinyfish_fetch.py`.

- [x] **5. Slice 4 — Preset and Connected Apps**
  - **Red:** the preset test expects `pro_cloud.news_search == "tinyfish"`, and the Connected Apps field-spec test expects `api_key` as a password input.
  - **Green:** change `engine/integrations/presets.py`, and update the `pro_cloud` description in `web/src/locales/en-US.json` and `pt-BR.json`.
  - **Verify:** `uv run pytest -k "preset or field_spec"`.

- [ ] **6. Slice 5 — Live smoke (opt-in)**
  - Add a `pytest -m eval` test: one `pt-BR` site search on `sebrae.com.br` and one fetch, skipped without `TINYFISH_API_KEY`.
  - **Verify:** `TINYFISH_API_KEY=… uv run pytest -m eval -k tinyfish`.

- [x] **7. Docs & Universal Quality Gate**
  - Update `docs/guides/environment-and-credentials.md` with `TINYFISH_API_KEY`, where to get it, and both published free limits.
  - Update the `README.md` plugin table, `F05`, `F07` and `docs/plans/ROADMAP.md`.
  - **Verify:** `sh scripts/check.sh` passes.
