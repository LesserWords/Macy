# admin-ui Delta Specification

## MODIFIED Requirements

### Requirement: Bilingual admin UI with persistent user locale
Studio SHALL present labels in Portuguese (Brazil) or English (US) and SHALL store the user's choice in `users.ui_locale` through `PUT /api/v1/auth/me/locale`. After sign-in, Studio SHALL apply the stored language. The UI language SHALL NOT change the campaign content language.

#### Scenario: Switching UI language updates labels and persists
- **WHEN** a signed-in user switches the Studio language
- **THEN** Studio saves the choice, `GET /api/v1/auth/me` returns it, and an unsupported value or a request without the CSRF header is refused
- **Tests:** `tests/test_m16_03_streamlit_leftovers.py::test_studio_saves_the_ui_language`

#### Scenario: UI locale is independent of campaign content language
- **WHEN** a user saves `en-US` as the UI language for a workspace with a `pt-BR` campaign
- **THEN** the campaign content language stays `pt-BR`
- **Tests:** `tests/test_m16_03_streamlit_leftovers.py::test_studio_saves_the_ui_language`

### Requirement: Bilingual 3-step first-boot setup wizard and J-POCKET E2E
Studio SHALL display a bilingual (`pt-BR`/`en-US`) 3-step Onboarding Wizard instead of sign-in while no workspace exists, allowing users to create an admin account, toggle capability plugins, select an integration stack preset, and auto-seed from a website URL, covered by offline E2E journey `J-POCKET` (`ADR-031`, `F22 AC8`).

#### Scenario: J-POCKET offline E2E completes 3-step onboarding and runs a filtered UI audit
- **WHEN** `J-POCKET` completes the three wizard steps with `pocket_free` and the editorial pipeline off
- **THEN** Macy creates the admin, workspace, capabilities, and preset apps, opens a session, refuses a second setup, hides editorial screens, and runs a single-URL audit without an unhandled error
- **Tests:** `tests/e2e/test_j_pocket_onboarding.py::test_j_pocket_setup_wizard_and_path_b_stateless_smoke`, `tests/test_m16_02_onboarding_api.py::test_first_boot_wizard_sets_up_workspace_and_signs_in`

### Requirement: Capability-gated Team & Invites panel and Magic Invite redemption screen
Studio SHALL show the **Team** section of Workspace Settings when `team-collab` is enabled and SHALL show the join page whenever `?invite=<token>` is present (`ADR-029`, `ADR-037`, `F19`).

#### Scenario: Invited editor redeems Magic Invite link in browser and approves content
- **WHEN** an `admin` sends an invite from Workspace Settings and the invited `editor` opens the link and submits a password
- **THEN** the `editor` joins the workspace, can approve content ideas, and remains blocked from saving Connected Apps
- **Tests:** `tests/e2e/test_j_team_invites.py::test_j_team_invite_redemption_and_editor_workflow`, `tests/test_m16_02_join_api.py::test_join_creates_account_with_password_and_signs_in`

## REMOVED Requirements

### Requirement: Translation catalog completeness gate
**Reason:** The gettext catalogues served only Streamlit.
**Migration:** Studio catalogues `web/src/locales/*.json`; `web/src/__tests__/i18n.test.ts` fails CI on a missing or empty key.

### Requirement: Locale-aware date and currency formatting
**Reason:** The Python formatters had only Streamlit callers.
**Migration:** Studio formats dates and USD amounts with `Intl` and the active UI language.

### Requirement: Capability-filtered sidebar and integration surfaces
**Reason:** `app.py` is deleted.
**Migration:** Requirement "Capability-aware Marketing Studio Shell, Home, and Content Ideas SPA" and `ADR-042` service enforcement.
