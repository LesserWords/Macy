# Tasks — source URLs in events and logs

## Vertical Slices (`Red → Green → Refactor`)

- [ ] **S1. Mask source URLs in events, errors and logs**
  - **Red:** `tests/test_source_event_urls.py`.
  - **Green:** `engine/services.py`; `engine/research.py`; `engine/integrations/rss.py`; `engine/safe_http.py`; `engine/observability.py`.
  - **Verify:** `uv run pytest tests/test_source_event_urls.py`.
