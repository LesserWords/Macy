# Tasks — `M15-05`

## Vertical Slices (`Red → Green → Refactor`)

- [x] **1. OpenSpec Proposal & Validation**
  - Propose `2026-12-06-m15-05-google-sign-in` (`access` delta) and run `openspec validate --all --strict --no-interactive`.

- [x] **2. Slice 1 — Google routes**
  - **Test:** `test_google_sign_in_opens_session`, `test_google_sign_in_refuses_bad_flow`, `test_google_provider_off_without_config`.
  - **Code:** `engine/api/google_oidc.py`, `engine/api/routes_auth.py`.

- [x] **3. Slice 2 — Sign-in screen**
  - **Test:** `web/src/__tests__/SignIn.test.tsx`.
  - **Code:** `web/src/components/SignIn.tsx`, `App.tsx`, locale keys.

- [x] **4. Docs & Quality Gate**
  - Tick `M15-05` in `M15.md` and `ROADMAP.md`; update `F01`, `ADR-040`, user and admin guides.
  - Pass `sh scripts/check.sh`, `npm --prefix web test`, `npm --prefix web run typecheck`.
