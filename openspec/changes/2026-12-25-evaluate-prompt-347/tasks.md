# Tasks — Evaluate prompt and ingested evidence

## Vertical Slices (`Red → Green → Refactor`)

- [x] **S1. The evaluate prompt says which evidence Macy checked (#347)**
  - **Red:** `tests/test_evaluator.py`; live case in `evals/test_regression.py`.
  - **Green:** `prompts/evaluate.md`; F14 AC11.
  - **Verify:** `uv run pytest tests/test_evaluator.py`; `uv run pytest evals/test_regression.py -m eval -k evaluate` (paid).
