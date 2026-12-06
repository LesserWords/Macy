# Tasks — `H2-04`

## Vertical Slices (`Red → Green → Refactor`)

- [x] **1. OpenSpec Proposal & Validation**
  - Propose `2026-12-05-h2-04-abuse-case-harness` (`access` delta) and run `openspec validate --all --strict --no-interactive`.

- [x] **2. Slice 1 — Shared Harness & Tenant Isolation**
  - **Test:** `test_member_of_a_cannot_act_on_workspace_b` (scenario "Cross-tenant call").
  - **Code:** move `workspace_actions`, `call_as` to `tests/contracts/harness.py`; `H1-02` test imports them.

- [x] **3. Slice 2 — Credential Writers**
  - **Red:** `test_every_credential_writer_is_classified` fails with an empty `CREDENTIAL_WRITERS` (14 unclassified).
  - **Green:** classify 14 writers; proof tests `test_actor_writers_use_the_action_policy`, `test_secret_writers_reject_a_wrong_secret` (scenario "Wrong secret"), `test_oauth_writers_are_called_only_by_the_provider`, `test_operator_writers_are_unreachable_from_api_mcp_and_ui`, `test_first_boot_writer_refuses_once_a_workspace_exists`.

- [x] **4. Capability Hook**
  - Skipped `test_disabled_capability_denies_its_actions` links to `ADR-042` (`M16-01`).

- [x] **5. Docs & Universal Quality Gate**
  - Developer guide "Abuse-Case Harness (`H2-04`)"; tick `H2-04` in `docs/plans/H2.md` and `ROADMAP.md`.
  - Pass `sh scripts/check.sh`.
