# Tasks — #289, #290

## Vertical Slices (`Red → Green → Refactor`)

- [x] **S1. Load states of the settings panels (#289, #290)**
  - **Red:** write failing tests in `web/src/__tests__/SettingsLoadStates.test.tsx`.
  - **Green:** `web/src/App.tsx`, `web/src/components/LoadGate.tsx`, `web/src/locales/`.
  - **Verify:** `npm --prefix web test`, `npm --prefix web run typecheck`, `npm --prefix web run build`.
