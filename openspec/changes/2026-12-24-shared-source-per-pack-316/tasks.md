# Tasks — #316

## Vertical Slices (`Red → Green → Refactor`)

- [x] **S1. One shared source per pack and domain (#316)**
  - **Red:** `tests/test_issue_316_pack_domain.py`, `tests/test_schema_constraints.py`.
  - **Green:** `db/migrations/20261223000001_sources_domain_per_pack.sql`, `db/schema.sql`, `engine/db.py`.

**Verify:** `sh scripts/check.sh`.
