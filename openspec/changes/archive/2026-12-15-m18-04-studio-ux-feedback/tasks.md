# Tasks — `M18-04` Studio UX review fixes (yellow findings)

## Vertical Slices (`Red → Green → Refactor`)

- [x] **1. OpenSpec proposal and issue**
  - **Verify:** `npx --yes @fission-ai/openspec@1.16.0 validate --all --strict --no-interactive`.

- [x] **2. Y1–Y3 Connect AI modal and MCP warning**
  - **Red:** failing tests in `ConnectAI.test.tsx` and the J-STUDIO journey `test_j_studio_m18_04_feedback_and_clarity`.
  - **Green:** `ConnectAIDrawer.tsx`, `App.tsx`, locales.

- [x] **3. Y4, Y9 Short menu and language menu**
  - **Red:** failing tests in `Home.test.tsx` and `WorkspaceSwitcher.test.tsx`.
  - **Green:** `AppShell.tsx`, `App.tsx`, locales.

- [x] **4. Y5–Y8 Save reason, required fields, empty screens, switches**
  - **Red:** failing tests in `CampaignBrandSettings.test.tsx`, `SourcesSettings.test.tsx`, `UsabilityPolish.test.tsx`, and `AdminSettings.test.tsx`.
  - **Green:** `CampaignSettings.tsx`, `SourcesSettings.tsx`, `ContentIdeas.tsx`, `DraftQueue.tsx`, `Settings.tsx`, locales.

- [x] **5. Quality gate and browser check**
  - **Verify:** `sh scripts/check.sh`; screenshots against a running Studio.
