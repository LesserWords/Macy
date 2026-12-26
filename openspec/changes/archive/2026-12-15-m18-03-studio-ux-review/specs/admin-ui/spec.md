# admin-ui Delta Specification

## ADDED Requirements

### Requirement: Studio keeps screen and unsaved work
`web/` SHALL give each screen and each settings panel its own path, SHALL restore the screen from the path on load and on Back, and SHALL keep unsaved Campaign changes when the user changes screen. `engine/api` SHALL serve `index.html` for an unknown path that has no file extension and is outside `/api/` (`M18-03`).

#### Scenario: Reload keeps the screen
- **WHEN** a member opens `/configuracoes/fontes` directly or reloads it
- **THEN** the API returns `index.html` and Studio shows Settings with the Sources panel open
- **Tests:** `tests/test_m18_03_spa_fallback.py::test_screen_paths_serve_the_studio_but_api_and_files_still_404`, `tests/e2e/test_marketing_studio_e2e.py::test_j_studio_m18_03_ux_review_fixes`, `web/src/__tests__/Routes.test.ts`

#### Scenario: Unknown API path stays an API error
- **WHEN** a client requests an unknown `/api/` path
- **THEN** the API returns `404` and not `index.html`
- **Tests:** `tests/test_m18_03_spa_fallback.py::test_screen_paths_serve_the_studio_but_api_and_files_still_404`

#### Scenario: Campaign changes survive a tab change
- **WHEN** an admin ticks a day in Campaign, opens another screen, and comes back
- **THEN** the day stays ticked and the form shows **Unsaved changes** until Save
- **Tests:** `tests/e2e/test_marketing_studio_e2e.py::test_j_studio_m18_03_ux_review_fixes`, `web/src/__tests__/CampaignBrandSettings.test.tsx`

### Requirement: Studio shows readiness and true app status
`web/` SHALL show a readiness checklist (sources, brand voice, apps, run) on Home with the per-run cap next to the run button. Connected Apps SHALL count verified apps, SHALL show each app state as a word, an icon, and a colour with the last test time, and SHALL offer **Test all** (`M18-03`).

#### Scenario: Home shows what is missing before a run
- **WHEN** a workspace has no sources and no brand voice
- **THEN** Home marks both steps as not done with a link to each panel and shows the per-run cap
- **Tests:** `tests/e2e/test_marketing_studio_e2e.py::test_j_studio_m18_03_ux_review_fixes`, `web/src/__tests__/Home.test.tsx`

#### Scenario: App status does not contradict itself
- **WHEN** one of six apps passed its last test and five are not tested
- **THEN** the Settings tile says **1 of 6 verified** and each app shows its own state and last test time
- **Tests:** `tests/e2e/test_marketing_studio_e2e.py::test_j_studio_m18_03_ux_review_fixes`, `web/src/__tests__/ConnectedApps.test.tsx`

### Requirement: Studio is visually and verbally consistent
`web/` SHALL use one primary button style, one content width, and one title size on every screen; SHALL show pointer cursors on enabled buttons; SHALL translate plugin field titles and options; SHALL avoid `Gate 1` and `RBAC` in UI text; and SHALL set `<html lang>` to the UI language (`M18-03`).

#### Scenario: Language attribute follows the UI
- **WHEN** the user switches the UI to `pt-BR`
- **THEN** `document.documentElement.lang` is `pt-BR`
- **Tests:** `tests/e2e/test_marketing_studio_e2e.py::test_j_studio_m18_03_ux_review_fixes`, `web/src/__tests__/i18n.test.ts`
