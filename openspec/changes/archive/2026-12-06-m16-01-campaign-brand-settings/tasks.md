# Tasks — `M16-01` Campaign and Brand Settings

## Vertical Slices (`Red → Green → Refactor`)

- [x] **1. OpenSpec Proposal & Validation**
  - Propose `2026-12-06-m16-01-campaign-brand-settings` (`admin-ui` delta) and run `openspec validate --all --strict --no-interactive`.

- [x] **2. Slice 1 — Campaign schedule and strategy**
  - **Red:** `tests/test_m16_01_campaign_brand_api.py` saves `0 9 * * 1` with preset weights and gets `400` for bad weights or cron; `web/src/__tests__/CampaignBrandSettings.test.tsx` maps the schedule and checks preset sums.
  - **Green:** Campaign routes, `web/src/lib/schedule.ts`, `web/src/pages/settings/CampaignSettings.tsx`.

- [x] **3. Slice 2 — Brand Voice**
  - **Red:** Brand chips save; YAML export and import round-trip; blank voice gets `400`.
  - **Green:** Brand routes and `web/src/pages/settings/BrandSettings.tsx`.

- [x] **4. Docs & Universal Quality Gate**
  - Update `F19`, `user-guide.md`, and tick the items in `docs/plans/M16.md`.
  - Pass `sh scripts/check.sh`.
