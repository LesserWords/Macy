# Tasks — source URLs in events and logs

## Vertical Slices (`Red → Green → Refactor`)

- [x] **S1. Mask source URLs in events, errors and logs**
  - **Red:** `tests/test_source_event_urls.py`.
  - **Green:** `engine/services.py`; `engine/research.py`; `engine/integrations/rss.py`; `engine/safe_http.py`; `engine/observability.py`.
  - **Verify:** `uv run pytest tests/test_source_event_urls.py`.

- [x] **S2. Mask app addresses, sitemap and onboarding errors**
  - **Red:** `tests/test_source_event_urls.py`.
  - **Green:** `engine/services.py`; `engine/safe_http.py`; `engine/sitemap.py`; `engine/onboarding.py`; `engine/integrations/openai_compat.py`; `engine/observability.py`; `engine/cli.py`; `pyproject.toml`; `uv.lock`.
  - **Verify:** `uv run pytest tests/test_source_event_urls.py`.

- [x] **S3. Keep request, page, article and monitor addresses out of logs and events**
  - **Red:** `tests/test_source_event_urls.py`.
  - **Green:** `engine/observability.py`; `engine/safe_http.py`; `engine/research.py`; `engine/crawl/crawler.py`; `engine/monitors/runner.py`; `engine/strategy/brief.py`; `engine/integrations/markdown_export.py`; `engine/integrations/openai_compat.py`; `engine/services.py`.
  - **Verify:** `uv run pytest tests/test_source_event_urls.py`.

- [x] **S4. Stop cleanly on a refused app address and hide the last forms of a credential**
  - **Red:** `tests/test_source_event_urls.py`.
  - **Green:** `engine/safe_http.py`; `engine/integrations/openai_compat.py`; `engine/integrations/markdown_export.py`; `engine/quality/evaluate.py`; `engine/services.py`; `engine/sitemap.py`; `engine/crawl/crawler.py`; `engine/monitors/runner.py`; `engine/db.py`.
  - **Verify:** `uv run pytest tests/test_source_event_urls.py`.

- [x] **S5. Close the same gaps for chat runs, draft imports, page links and redirects**
  - **Red:** `tests/test_source_event_urls.py`.
  - **Green:** `engine/services.py`; `engine/db.py`; `engine/safe_http.py`; `engine/audit/links.py`; `engine/crawl/crawler.py`; `engine/integrations/trafilatura_extractor.py`.
  - **Verify:** `uv run pytest tests/test_source_event_urls.py`.
