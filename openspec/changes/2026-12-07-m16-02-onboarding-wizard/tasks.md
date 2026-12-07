# Tasks — `M16-02` Onboarding Wizard

## Vertical Slices (`Red → Green → Refactor`)

- [x] **1. OpenSpec Proposal & Validation**
  - Propose `2026-12-07-m16-02-onboarding-wizard` (`admin-ui` delta) and run `openspec validate --all --strict --no-interactive`.

- [x] **2. Slice 1 — Setup API and wizard**
  - **Red:** `tests/test_m16_02_onboarding_api.py` and `web/src/__tests__/OnboardingWizard.test.tsx`.
  - **Green:** setup routes in `engine/api/routes_auth.py`, the advisory lock in `services.bootstrap_onboarding`, and `web/src/pages/OnboardingWizard.tsx`.

- [x] **3. Docs & Universal Quality Gate**
  - Update `F19`, `F22`, `user-guide.md`, and `docs/plans/M16.md`.
  - Pass `sh scripts/check.sh`.
