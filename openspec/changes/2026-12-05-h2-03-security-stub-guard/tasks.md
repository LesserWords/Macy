# Tasks — `H2-03`

## Vertical Slices (`Red → Green → Refactor`)

- [x] **1. OpenSpec Proposal & Validation**
  - Propose `2026-12-05-h2-03-security-stub-guard` (`tooling` delta) and run `openspec validate --all --strict --no-interactive`.

- [x] **2. Slice 1 — Finder**
  - **Test:** `test_finder_catches_every_stub_form` (scenario "Every stub form is found").
  - **Code:** `tests/security_stubs.py::find_stubs`, `repo_stubs`.

- [x] **3. Slice 2 — Allowlist**
  - **Red:** `test_every_security_stub_is_allowlisted` and `test_allowlist_entries_are_live_and_reasoned` fail with an empty `ALLOWLIST` (11 unlisted stubs).
  - **Green:** Add 12 entries with reasons; add `_execute_require_member` to the guarded set.

- [x] **4. Docs & Universal Quality Gate**
  - Document acceptable stubs in `docs/guides/developer-guide.md`; tick `H2-03` in `docs/plans/H2.md` and `ROADMAP.md`.
  - Pass `sh scripts/check.sh`.
