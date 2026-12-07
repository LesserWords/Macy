# Tasks — `M16-03` Studio cutover (slice 1)

## Vertical Slices (`Red → Green → Refactor`)

- [x] **1. OpenSpec Proposal & Validation**
  - Propose `2026-12-07-m16-03-studio-cutover` (`operations` delta) and run `openspec validate --all --strict --no-interactive`.

- [x] **2. Slice 1 — Serve Studio at `/` in every stack**
  - **Red:** `tests/test_m16_03_studio_cutover.py`; redirect and route expectations in existing tests.
  - **Green:** `engine/api/app.py`, redirects, `web/vite.config.ts`, Compose files, `Caddyfile`, `Dockerfile`, `scripts/stack_smoke.py`, CI.

- [x] **3. Docs & Universal Quality Gate**
  - Update `docs/plans/M16.md`; pass `sh scripts/check.sh`.
