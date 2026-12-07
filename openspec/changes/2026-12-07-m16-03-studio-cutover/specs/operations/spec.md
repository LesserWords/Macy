# operations Delta Specification

## ADDED Requirements

### Requirement: Studio is the only browser surface
Every stack SHALL serve Macy Studio at `/` through `uvicorn engine.api.app:create_api_app --factory` and SHALL NOT run Streamlit; `/studio/*` SHALL redirect to `/` with its query (`ADR-041` §3 ends, `M16-03`).

#### Scenario: Studio at root
- **WHEN** a browser opens `/` or an old `/studio/?invite=…` link
- **THEN** Studio serves the SPA at `/`, and the old link redirects to `/?invite=…`
- **Tests:** `tests/test_m16_03_studio_cutover.py::test_spa_serves_at_root_and_old_studio_links_redirect`

#### Scenario: Pocket runs Studio and its worker
- **WHEN** Pocket starts with `EMBEDDED_WORKER=true`
- **THEN** the `macy` container migrates, serves Studio with uvicorn, and the API starts the embedded worker
- **Tests:** `tests/test_m16_03_studio_cutover.py::test_pocket_serves_studio_with_embedded_worker`, `tests/test_m16_03_studio_cutover.py::test_api_starts_the_embedded_worker`

#### Scenario: No stack runs Streamlit
- **WHEN** an operator renders any Compose file or builds the image
- **THEN** no service runs Streamlit or publishes `8501`, Team `studio` migrates before serving, and Caddy sends every non-MCP path to `studio:8000`
- **Tests:** `tests/test_m16_03_studio_cutover.py::test_no_stack_runs_streamlit`, `tests/test_m16_03_studio_cutover.py::test_team_studio_migrates_and_caddy_sends_the_rest_to_studio`, `tests/test_m16_03_studio_cutover.py::test_image_runs_studio`
