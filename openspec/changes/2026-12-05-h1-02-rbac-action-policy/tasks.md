# Tasks — `H1-02`

## Vertical Slices (`Red → Green → Refactor`)

- [x] **1. OpenSpec Proposal & Validation**
  - Propose `2026-12-05-h1-02-rbac-action-policy` (`access` delta) and run `openspec validate --all --strict --no-interactive`.

- [x] **2. Slice 1 — Policy completeness**
  - **Red:** `tests/test_h1_02_rbac_action_policy.py` requires one `ACTION_ROLES` entry per public workspace service.
  - **Green:** Add `ACTION_ROLES` and `_authorize` to `engine/services.py`.

- [x] **3. Slice 2 — Deny before work**
  - **Red:** Call every action denied to `viewer` or `editor` with that role and assert `PermissionError` before any other exception; assert `editor` is not denied its `write` actions.
  - **Green:** Route write and admin services through `_authorize` as their first workspace step.

- [x] **4. Slice 3 — MCP parity**
  - **Red:** A `viewer` personal access token calling `macy_import_draft` receives `PERMISSION_DENIED`.
  - **Green:** Covered by service enforcement.

- [x] **5. Docs & Universal Quality Gate**
  - Update `ADR-037`, `F01`, `docs/MCP.md` role table, and tick `H1-02` in `docs/plans/H1.md`.
  - Pass `sh scripts/check.sh`.
