# Tasks — OpenRouter models 5.6

## Vertical Slices (`Red → Green → Refactor`)

- [x] **S1. Default stage models name Opus 5.6**
  - **Red:** `tests/test_integrations.py`.
  - **Green:** `engine/integrations/openrouter.py`, `scripts/spike_openrouter.py`, guides.
  - **Verify:** `uv run pytest tests/test_integrations.py`.
- [x] **S2. Live eval with the new default** (paid, #267, #252). Results in ADR-007.
  - **Red:** `evals/test_image_prompt.py`: the checker rejected "no logos or lettering".
  - **Green:** the checker accepts a negated list; `prompts/image_prompt.md` aims for about 450 characters.
  - **Verify:** `uv run pytest -m eval` (needs `OPENROUTER_API_KEY` and `TEST_DATABASE_URL`).
