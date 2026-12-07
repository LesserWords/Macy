# Tasks — `M16-01` Studio Workspaces and Tokens

## Vertical Slices (`Red → Green → Refactor`)

- [x] **1. OpenSpec Proposal & Validation**
  - Propose `2026-12-06-m16-01-studio-workspaces-and-tokens` (`admin-ui` delta) and run `openspec validate --all --strict --no-interactive`.

- [x] **2. Slice 1 — Normalized roles and switcher**
  - **Red:** `tests/test_m16_01_studio_workspaces.py` expects `admin` for an owner and both workspaces for a two-workspace member; `web/src/__tests__/WorkspaceSwitcher.test.tsx` expects a switch and viewer navigation for an unknown role.
  - **Green:** Normalize roles in `engine/api/routes_auth.py`; add the switcher to `AppShell` and `App`.

- [x] **3. Slice 2 — Token list and revoke**
  - **Red:** The Studio API lists and revokes a token and the next MCP call fails; the drawer lists tokens and calls revoke.
  - **Green:** Add the list and **Revoke** to `ConnectAIDrawer`.

- [x] **4. Docs & Universal Quality Gate**
  - Update `F19`, `user-guide.md`, and tick the item in `docs/plans/M16.md`.
  - Pass `sh scripts/check.sh`.
