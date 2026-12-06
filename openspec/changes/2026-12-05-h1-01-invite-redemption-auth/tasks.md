# Tasks — `H1-01`

## Vertical Slices (`Red → Green → Refactor`)

- [x] **1. OpenSpec Proposal & Validation**
  - Propose `2026-12-05-h1-01-invite-redemption-auth` (`access` delta) and run `openspec validate --all --strict --no-interactive`.

- [x] **2. Slice 1 — Existing accounts prove identity; credentials never change**
  - **Red:** `tests/test_h1_01_invite_redemption_auth.py` — existing user without proof fails closed with the password hash unchanged; wrong password fails closed; correct password or matching `authenticated_email` succeeds without changing the hash.
  - **Green:** Update `_execute_accept_workspace_invite` in `engine/services.py`.

- [x] **3. Slice 2 — New accounts and no demotion**
  - **Red:** New email with password creates the user (`authenticated=True`); new email without password creates the user (`authenticated=False`); existing `admin` or `editor` invited at a lower role keeps the higher role.
  - **Green:** Return `authenticated` and compute `max(existing, invited)` role.

- [x] **4. Slice 3 — UI session only after authentication**
  - **Red:** `_render_invite_acceptance` does not set `local_auth_email` when redemption fails or is unauthenticated; it passes the current signed-in email.
  - **Green:** Update `app.py` and `locales/{pt_BR,en_US}`.

- [x] **5. Docs & Universal Quality Gate**
  - Update `ADR-037`, `F01`, `docs/guides/user-guide.md`, and tick `H1-01` in `docs/plans/H1.md`.
  - Pass `sh scripts/check.sh`.
