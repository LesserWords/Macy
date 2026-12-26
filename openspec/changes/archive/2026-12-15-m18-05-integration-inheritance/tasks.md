# Tasks — `M18-05` Integration inheritance

## Vertical Slices (`Red → Green → Refactor`)

- [x] **1. OpenSpec proposal and ADR-046**
  - **Verify:** `npx --yes @fission-ai/openspec@1.16.0 validate --all --strict --no-interactive`.

- [x] **2. Slice 1 — Link table and read-time resolution**
  - **Red:** `tests/test_m18_05_integration_inheritance.py` (resolution order, membership revocation, one hop, ledger stays per child).
  - **Green:** migration, `db/schema.sql`, `engine/db.py`, `engine/integrations/config.py`.

- [x] **3. Slice 2 — Services, RBAC, Test connection, list**
  - **Red:** tests for cross-tenant refusal, `ACTION_ROLES` entries, inherited Test connection, `inherited_from`.
  - **Green:** `engine/services.py`.

- [x] **4. Slice 3 — CLI and Studio API**
  - **Red:** CLI and `/admin/integrations/inherit` tests.
  - **Green:** `engine/cli.py`, `engine/api/routes_admin.py`.

- [x] **5. Slice 4 — Connected Apps UI**
  - **Red:** `web/src/__tests__/ConnectedApps*.test.tsx` cases for the **Inherited from** label, **Stop**, **Use apps from**, and the replace-own confirmation.
  - **Green:** `ConnectedApps.tsx`, `App.tsx`, locales.

- [x] **6. Docs and quality gate**
  - `F05`, user guide, environment-and-credentials guide, roadmap row.
  - **Verify:** `sh scripts/check.sh`; `npm --prefix web test`.
