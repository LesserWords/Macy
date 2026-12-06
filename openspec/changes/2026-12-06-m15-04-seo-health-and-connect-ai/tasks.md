# Tasks — `M15-04`

## Vertical Slices (`Red → Green → Refactor`)

- [x] **1. OpenSpec Proposal & Validation**
  - Propose `2026-12-06-m15-04-seo-health-and-connect-ai` (`admin-ui` delta) and run `openspec validate --all --strict --no-interactive`.

- [x] **2. Slice 1 — SEO Health screen**
  - **Test:** `web/src/__tests__/SeoHealth.test.tsx`.
  - **Code:** `web/src/pages/SeoHealth.tsx`, locale keys.

- [x] **3. Slice 2 — Connect AI drawer**
  - **Test:** `web/src/__tests__/ConnectAI.test.tsx`, `tests/test_m15_04_connect_info.py`.
  - **Code:** `web/src/components/ConnectAIDrawer.tsx`, `GET /api/v1/mcp/connect`.

- [ ] **4. Slice 3 — `J-STUDIO` journey and exit review** (second PR)
  - **Test:** `tests/e2e/test_marketing_studio_e2e.py`.
  - **Code:** CI wiring; user guide, `F19`, `ADR-036`; M15 exit review.
