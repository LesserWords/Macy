# Tasks — `H1-05`

## Vertical Slices (`Red → Green → Refactor`)

- [x] **1. OpenSpec Proposal & Validation**
  - Propose `2026-12-05-h1-05-oauth-consent` (`access` delta) and run `openspec validate --all --strict --no-interactive`.

- [x] **2. Slice 1 — Session Consent**
  - **Tests:** `test_consent_without_session_sends_user_to_sign_in` (scenario "Signed-out user"), `test_consent_post_needs_matching_csrf_token`, `test_google_only_user_approves_with_studio_session` (scenario "Google-only user"), `test_consent_errors_are_plain_400`.
  - **Code:** `engine/api/consent.py`; `services.approve_oauth_consent(user_id=…)`; consent removed from `engine/mcp/oauth.py`.

- [x] **3. Slice 2 — Client Transparency**
  - **Test:** `test_consent_shows_client_name_and_redirect_host` (scenario "Client transparency").
  - **Code:** `services.get_oauth_consent_request`, `db.get_pending_oauth_request`.

- [x] **4. Slice 3 — Refresh Replay**
  - **Test:** `test_refresh_token_replay_revokes_the_grant` (scenario "Replay after rotation").
  - **Code:** migration `20261205000001`, `db.rotate_oauth_tokens`, `db.revoke_oauth_grant_by_token_hash`, `services.load_oauth_refresh_token`.

- [x] **5. Slice 4 — Return After Sign-In**
  - **Test:** `web/src/__tests__/safeNext.test.ts`.
  - **Code:** `safeNext` in `web/src/lib/api.ts`; `App.tsx` redirects after sign-in.

- [x] **6. Docs & Universal Quality Gate**
  - `docs/MCP.md`, H1 plan, ROADMAP, ADR-040 action item; harness reclassification (`H2-04`).
  - Pass `sh scripts/check.sh`.
