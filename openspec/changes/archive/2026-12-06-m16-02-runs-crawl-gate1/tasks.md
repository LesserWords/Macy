# Tasks — `M16-02` Runs, Site Crawl, and Gate 1 Brief

## Vertical Slices (`Red → Green → Refactor`)

- [x] **1. OpenSpec Proposal & Validation**
  - Propose `2026-12-06-m16-02-runs-crawl-gate1` (`admin-ui` delta) and run `openspec validate --all --strict --no-interactive`.

- [x] **2. Slice 1 — Runs, crawl, and Gate 1 API and screens**
  - **Red:** `tests/test_m16_02_runs_crawl_gate1.py` and `web/src/__tests__/RunsAndCrawl.test.tsx`.
  - **Green:** routes in `engine/api/routes_editorial.py` and `engine/api/routes_audit.py`; `web/src/pages/Runs.tsx`; crawl mode in `web/src/pages/SeoHealth.tsx`.

- [x] **3. Docs & Universal Quality Gate**
  - Update `F19`, `user-guide.md`, and `docs/plans/M16.md`.
  - Pass `sh scripts/check.sh`.
