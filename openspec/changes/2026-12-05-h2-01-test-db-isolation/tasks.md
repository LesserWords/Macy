# Tasks — `H2-01`

## Vertical Slices (`Red → Green → Refactor`)

- [ ] **1. OpenSpec Proposal & Validation**
  - Propose `2026-12-05-h2-01-test-db-isolation` (`tooling` delta) and run `openspec validate --all --strict --no-interactive`.

- [ ] **2. Slice 1 — Resolver guard**
  - **Red:** `tests/test_h2_01_test_db_isolation.py` requires `resolve_test_db_env` to reject a missing or non-`_test` target and to derive role URLs.
  - **Green:** Add `tests/dbenv.py` and call it from `pytest_configure`.

- [ ] **3. Slice 2 — No hardcoded test database**
  - **Red:** Assert no file under `tests/` contains the default developer database address.
  - **Green:** Read the exported variables in every fixture, helper, and `monkeypatch.setenv`; fix `test_context_overlay`.

- [ ] **4. Slice 3 — Session wiring**
  - **Red:** Run `pytest --collect-only` in a subprocess with a non-`_test` target and assert it stops.
  - **Green:** Covered by Slice 1 wiring.

- [ ] **5. Docs, CI & Universal Quality Gate**
  - Create and migrate `macy_test` in CI and in `docs/guides/developer-guide.md`; tick `H2-01` in `docs/plans/H2.md`.
  - Pass `sh scripts/check.sh` to the end.
