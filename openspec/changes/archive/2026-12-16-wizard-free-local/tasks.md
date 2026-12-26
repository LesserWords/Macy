# Tasks — wizard free_local (#170)

- [x] **1. OpenSpec Proposal & Validation**
  - Propose `2026-12-16-wizard-free-local` (`admin-ui` delta).
  - **Verify:** `npx --yes @fission-ai/openspec@1.16.0 validate --all --strict --no-interactive`.

- [x] **2. Red**
  - API, Vitest and E2E tests fail before the change.

- [x] **3. Green**
  - `engine/api/routes_auth.py`, `web/src/pages/OnboardingWizard.tsx`, locales.

- [x] **4. Quality gate and review**
  - **Verify:** `sh scripts/check.sh`; `macy-code-reviewer` verdict in the PR body.

- [x] **5. #197: gate on the preset's LLM plugin**
  - `engine/api/routes_auth.py`; tests `test_setup_keeps_free_local_for_any_preset_with_a_local_llm`, `test_setup_reads_the_preset_name_as_presets_do`.
