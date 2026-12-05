# Tasks — `H1-06`

## Vertical Slices (`Red → Green → Refactor`)

- [x] **1. OpenSpec Proposal & Validation**
  - Propose `2026-12-05-h1-06-sessions-and-async-io` (`access` delta) and run `openspec validate --all --strict --no-interactive`.

- [x] **2. Slice 1 — Server-Side Sessions**
  - **Tests:** `test_logout_ends_the_session` (scenario "Sign-out"), `test_password_change_ends_existing_sessions` (scenario "Password change"), `test_app_encryption_key_cannot_forge_a_session` (scenario "Forged cookie"), `test_fastapi_session_lookup_guards`.
  - **Code:** migration `20261205000002`, `db` session functions, `services.create_user_session` / `resolve_user_session` / `end_user_session`, `deps.get_current_user`, `routes_auth`, `consent`.

- [x] **3. Slice 2 — Secure Cookies**
  - **Test:** `test_session_cookies_are_secure_outside_local` (scenario "Production sign-in").
  - **Code:** `deps.cookie_secure`.

- [x] **4. Slice 3 — Off-Loop Token Checks**
  - **Tests:** `test_mcp_bearer_verification_runs_off_the_event_loop` (scenario "Bearer check"), `test_oauth_provider_calls_services_off_the_event_loop`.
  - **Code:** `BearerAuthASGIMiddleware._resolve_pat_actor`, `MacyOAuthProvider`.

- [x] **5. Docs & Universal Quality Gate**
  - H1 plan, ROADMAP, ADR-040 action items, developer guide (harness `sign-in` kind).
  - Pass `sh scripts/check.sh`.
