# Tasks — `M18-03` Studio UX review fixes

## Vertical Slices (`Red → Green → Refactor`)

- [x] **1. OpenSpec proposal and issue**
  - **Verify:** `npx --yes @fission-ai/openspec@1.16.0 validate --all --strict --no-interactive`.

- [x] **2. R4 One URL per screen**
  - **Red:** failing tests in `web/src/__tests__/Routes.test.ts`, `tests/test_m18_03_spa_fallback.py`, and the J-STUDIO journey `test_j_studio_m18_03_ux_review_fixes`.
  - **Green:** `web/src/lib/routes.ts`, `App.tsx`, `SettingsDeck.tsx`, `engine/api/app.py`.
  - **Verify:** `npm --prefix web test`; `uv run pytest tests/test_m18_03_spa_fallback.py`.

- [x] **3. R1 Unsaved changes**
  - **Red:** failing test in `CampaignBrandSettings.test.tsx`.
  - **Green:** `CampaignSettings.tsx`, locales.
  - **Verify:** `npm --prefix web test`.

- [x] **4. R3 App status**
  - **Red:** failing tests in `ConnectedApps.test.tsx`.
  - **Green:** `ConnectedApps.tsx`, `App.tsx`, locales.
  - **Verify:** `npm --prefix web test`.

- [x] **5. R2 Readiness checklist**
  - **Red:** failing tests in `Home.test.tsx`.
  - **Green:** `Home.tsx`, `App.tsx`, locales.
  - **Verify:** `npm --prefix web test`.

- [x] **6. G1–G5 Consistency**
  - **Red:** failing tests for `lang`, field translation, and plain words.
  - **Green:** `i18n.ts`, `index.css`, `AppShell.tsx`, `Runs.tsx`, settings forms, locales.
  - **Verify:** `npm --prefix web test`.

- [x] **7. Quality gate and browser check**
  - **Verify:** `sh scripts/check.sh`; screenshots against a running Studio.
