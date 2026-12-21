# Tasks — `M18-06` S8c (#211)

## Vertical Slices (`Red → Green → Refactor`)

- [x] **S1. Service, spend, proposals, MCP and REST.** Part of #211.
  - **Red:** `tests/test_m18_06_image_prompt.py` (preview, spend, local, deny cases, slot proposals, MCP, REST).
  - **Green:** `image_prompt` kind, `prompts/image_prompt.md`, `engine/production/image_prompt.py`, migration `20261221000001_ai_proposal_kind.sql`, MCP and REST arguments.
  - **Verify:** `uv run pytest tests/test_m18_06_image_prompt.py`.
  - **Eval:** `evals/test_image_prompt.py` with `evals/cases/image_prompt.yaml` (#252). Offline checks run in CI. The live `-m eval -k image_prompt` run is owed: no `OPENROUTER_API_KEY` yet.

- [x] **S2. Studio.** Closes #211 (by hand, after merge into `dev`).
  - **Red:** `web/src/__tests__/ImageSlots.test.tsx` accepts an `image_prompt` result; an e2e journey step with axe.
  - **Green:** **Send to AI** on each `ImageSlotCard`, disabled with a visible reason; paste-back; inbox rows accepted through the slot route; `admin-ui` spec delta.
  - **Verify:** `npm --prefix web test -- --run`; `uv run pytest tests/e2e/test_marketing_studio_e2e.py -k image`.
