# Tasks — format slug validation (#169)

## Vertical Slices (`Red → Green → Refactor`)

- [x] **1. OpenSpec Proposal & Validation**
  - Propose `2026-12-16-fix-format-slug-validation` (`mcp-server` delta).
  - **Verify:** `npx --yes @fission-ai/openspec@1.16.0 validate --all --strict --no-interactive`.

- [x] **2. Red**
  - `tests/test_format_slug_validation.py` fails on each unsafe or unknown slug.

- [x] **3. Green**
  - `engine/config.py`, `engine/services.py`.
  - **Verify:** `uv run pytest tests/test_format_slug_validation.py tests/test_config.py tests/test_stateless_cli_mcp.py`.

- [x] **4. Quality gate and review**
  - **Verify:** `sh scripts/check.sh`; `macy-code-reviewer` verdict in the PR body.
