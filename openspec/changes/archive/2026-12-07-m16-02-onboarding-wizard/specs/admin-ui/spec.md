# admin-ui Delta Specification

## ADDED Requirements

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
