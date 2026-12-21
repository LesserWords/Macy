# admin-ui Delta Specification

## MODIFIED Requirements

### Requirement: Studio first-boot Onboarding Wizard
While the database has zero workspaces, Studio SHALL show a 3-step wizard (Account → Features & apps → Website) that provisions the first admin, workspace, capabilities, and stack preset, optionally auto-seeds from the website, and signs the admin in; after setup the setup route SHALL refuse with `403` (`ADR-031`).

#### Scenario: Fresh boot through the wizard
- **WHEN** a person completes the wizard on an empty database with `pocket_free` and a website
- **THEN** the workspace exists with the chosen capabilities, the preset apps, and a seeded brand; the person is signed in as admin; setup is no longer needed and a second setup returns `403`
- **Tests:** `tests/test_m16_02_onboarding_api.py::test_first_boot_wizard_sets_up_workspace_and_signs_in`, `web/src/__tests__/OnboardingWizard.test.tsx`

#### Scenario: Password required
- **WHEN** the wizard posts an empty password
- **THEN** setup is refused and stays needed; a later setup whose website cannot be read still finishes and reports `seed_error`
- **Tests:** `tests/test_m16_02_onboarding_api.py::test_first_boot_wizard_needs_a_password`

#### Scenario: Docker or LAN AI address sets free_local
- **WHEN** a person picks `local_ollama` and enters a non-loopback address (or none) and ticks **Free on a private (LAN) address**
- **THEN** setup stores `free_local = true` in the `llm` settings and Connected apps **Test** is OK; the box is hidden for a loopback address and `free_local` is stored as `false` when it is not sent
- **Tests:** `tests/test_m16_02_onboarding_api.py::test_setup_stores_free_local_only_when_sent`, `tests/e2e/test_j_pocket_onboarding.py::test_j_pocket_wizard_free_local_makes_docker_host_test_ok`, `web/src/__tests__/OnboardingWizard.test.tsx`

#### Scenario: Presets whose LLM does not take free_local ignore it
- **WHEN** setup posts `free_local = true` with a preset whose LLM plugin is not `ollama` or `openai_compat` (for example `pro_cloud`)
- **THEN** setup succeeds and `free_local` is not stored in the `llm` settings; a preset with an `ollama` or `openai_compat` LLM keeps it (#197)
- **Tests:** `tests/test_m16_02_onboarding_api.py::test_setup_ignores_free_local_without_a_local_llm`, `tests/test_m16_02_onboarding_api.py::test_setup_keeps_free_local_for_any_preset_with_a_local_llm`, `tests/test_m16_02_onboarding_api.py::test_setup_reads_the_preset_name_as_presets_do`
