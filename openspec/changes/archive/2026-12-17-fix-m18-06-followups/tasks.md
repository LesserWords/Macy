# Tasks — M18-06 follow-ups

## Vertical Slices (`Red → Green → Refactor`)

- [x] **S1. Red evidence fails on assertions only (#212)**
  - **Red:** `tests/test_h2_06_templates.py`.
  - **Green:** `scripts/red_evidence.py`, `ADR-043`, developer guide.
  - **Verify:** `uv run pytest tests/test_h2_06_templates.py`.

- [x] **S2. Traceability per ticked slice (#213)**
  - **Red:** `tests/test_h2_05_traceability.py`.
  - **Green:** `scripts/check_traceability.py`, milestone delivery runbook.
  - **Verify:** `uv run python scripts/check_traceability.py`.

- [x] **S3. Send to AI: save race and old revisions (#205)**
  - **Red:** `tests/test_m18_06_ai_actions_integrated.py`.
  - **Green:** `engine/services.py` (`_execute_edit_draft`, `_execute_run_ai_action`, accept without the message match); user guide; `F15` AC13; `F17` AC7.
  - **As built:** the disabled-target reason was already visible text with `aria-describedby` (S5). Integrated AI falls back to OpenRouter without an `llm` app, so it stays enabled; the user guide says so. Each J-STUDIO journey seeds its own workspace, so the integrated-run journey leaks no state.
  - **Verify:** `uv run pytest tests/test_m18_06_ai_actions_integrated.py tests/test_m18_06_ai_proposals.py`.

- [x] **S4. Proposals: stale parity and locked drafts (#207)**
  - **Red:** `tests/test_m18_06_ai_proposals.py`.
  - **Green:** `engine/services.py` (`_is_stale`, propose status check), `engine/db.py` (`lock_draft` uses `FOR NO KEY UPDATE`; the erasure predicate is commented for the tenant-scope lint), `web/src/components/LineDiff.tsx` shared by `SendToAI` and `ProposalsInbox`.
  - **As built:** the 20-pending cap still counts without a lock; a race can store one or two extra proposals, which is harmless.
  - **Verify:** `uv run pytest tests/test_m18_06_ai_proposals.py`; `npm --prefix web test`.

- [x] **S5. CLI integrations through the service (#209)**
  - **Red:** `tests/test_m18_06_llm_local.py`.
  - **Green:** `engine/cli.py` (no direct `set_workspace_integration`); developer guide. `test_cli_integrations_set_and_rotate_key` now gives its user the `admin` role.
  - **Verify:** `uv run pytest tests/test_m18_06_llm_local.py tests/test_integrations.py`.

- [x] **S6. Live e2e dispatch tests the staging variable (#215)**
  - **Red:** `tests/test_h1_07_docs_and_ci_sync.py::test_release_live_e2e_tests_the_staging_variable`.
  - **Green:** `.github/workflows/e2e-live.yml` (`staging_url` default `''`); `docs/runbook.md` release steps 4 and 5.

- [x] **S7. Reading-layout journey covers both passage scenarios (#217)**
  - **Tests:** `test_j_studio_m18_06_reading_layout` seeds two resolving quotes, checks that marker B opens finding B, and edits a quoted sentence away and saves it.
  - **As built:** test-only; the behaviour exists, so no red commit can fail first.

- [x] **S8. Archived changes keep working links (#219)**
  - **Red:** `tests/test_h1_07_docs_and_ci_sync.py::test_archived_changes_have_no_broken_relative_links`.
  - **Green:** 68 relative links in 40 archived changes get one more `../`; `docs/plans/README.md` step 9 runs the check after `openspec archive`.

- [x] **S9. Runbook rules from the M18-06 close-out (#220)**
  - Docs only: checklist item 15 (`MODIFIED` headers, 500 characters), the `stack-smoke` port 443 flake, an archive dry run before the close-out PR, `agy` surveys in the brief, and §6.4 procedural docs.

- [x] **S10. Send to AI change request on one passage (#200)**
  - **Red:** `web/src/__tests__/SendToAI.test.tsx`, `web/src/__tests__/anchors.test.ts`, `tests/e2e/test_marketing_studio_e2e.py::test_j_studio_m18_06_passage_picker`.
  - **Green:** `web/src/lib/anchors.ts` (`passageAnchor`), `web/src/components/SendToAI.tsx`, `web/src/pages/DraftStudio.tsx`, locales; user guide; `F15` AC12.
  - **As built:** the server already accepted `passage` (S3a); this slice adds the Studio picker only. Claim quotes get no button: a claim is changed through its finding or a selection. A selection needs a mouse or caret browsing; the finding button works from the keyboard.
  - **Verify:** `npm --prefix web test`; `uv run pytest tests/e2e/test_marketing_studio_e2e.py -k passage_picker`.
