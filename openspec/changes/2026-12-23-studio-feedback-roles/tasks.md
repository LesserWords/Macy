# Tasks — #307, #309, #311, #313, #325, #331, #338, #339

## Vertical Slices (`Red → Green → Refactor`)

- [x] **S1. Open invites only (#311)**
  - **Red:** `tests/test_m16_01_admin_api.py`.
  - **Green:** `engine/db.py`.
- [x] **S2. Connected Apps form and Home decisions (#313, #309)**
  - **Red:** `web/src/__tests__/StudioRoles.test.tsx`.
  - **Green:** `web/src/pages/settings/ConnectedApps.tsx`, `web/src/pages/Home.tsx`, `web/src/App.tsx`.
- [x] **S3. Load and action feedback (#307)**
  - **Red:** `web/src/__tests__/StudioFailures.test.tsx`.
  - **Green:** `web/src/App.tsx`, `web/src/pages/`, `web/src/locales/`.
  - **Verify:** `npm --prefix web test`, `npm --prefix web run typecheck`, `npm --prefix web run build`.
- [x] **S4. Draft Studio roles, unsaved text, action results and publish mode (#309, #325, #331, #338, #339)**
  - **Red:** `web/src/__tests__/`, `tests/test_contracts.py`, `tests/test_publishing.py`.
  - **Green:** `web/src/`, `engine/contracts.py`, `engine/integrations/`.
  - **Verify:** `npm --prefix web test`, `npm --prefix web run typecheck`, `npm --prefix web run build`, `sh scripts/check.sh`.
