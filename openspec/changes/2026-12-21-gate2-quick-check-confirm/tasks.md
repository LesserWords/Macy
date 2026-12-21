# Tasks — confirm approving a Quick-check-only draft (#229)

## Vertical Slices (`Red → Green → Refactor`)

- [x] **1. OpenSpec Proposal & Validation**
  - Propose `2026-12-21-gate2-quick-check-confirm` (`admin-ui` delta).
  - **Verify:** `npx --yes @fission-ai/openspec@1.16.0 validate --all --strict --no-interactive`.

- [x] **2. Red**
  - `web/src/__tests__/DraftStudioGate2.test.tsx` fails: Approve on a Quick-check-only draft calls `onApprove` with no dialog.

- [ ] **3. Green**
  - `web/src/pages/DraftStudio.tsx`, `web/src/locales/en-US.json`, `web/src/locales/pt-BR.json`.
  - **Verify:** `npm --prefix web test -- DraftStudioGate2`.

- [ ] **4. Quality gate and review**
  - **Verify:** `sh scripts/check.sh`; `macy-code-reviewer` verdict in the PR body.
