# Tasks — OpenRouter models 5.6

## Vertical Slices (`Red → Green → Refactor`)

- [x] **S1. Default stage models name Opus 5.6**
  - **Red:** `tests/test_integrations.py`.
  - **Green:** `engine/integrations/openrouter.py`, `scripts/spike_openrouter.py`, guides.
  - **Verify:** `uv run pytest tests/test_integrations.py`.
- [ ] Live eval with the new default (paid; owner runs it, #267).
