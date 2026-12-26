# Tasks — password length

## Vertical Slices (`Red → Green → Refactor`)

- [x] **S1. A new password has 12 to 256 characters**
  - **Red:** `tests/test_password_length.py`; `web/src/__tests__/OnboardingWizard.test.tsx`; `web/src/__tests__/Join.test.tsx`; `tests/e2e/test_j_team_invites.py`.
  - **Green:** `engine/passwords.py`; `engine/api/errors.py`; `engine/api/routes_auth.py`; `engine/cli.py`; `web/src/lib/password.ts`; `web/src/pages/OnboardingWizard.tsx`; `web/src/pages/Join.tsx`; `web/src/App.tsx`.
  - **Verify:** `uv run pytest tests/test_password_length.py tests/test_local_auth.py tests/test_onboarding.py`; `npm test` in `web/`.
