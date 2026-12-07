# operations Delta Specification

## ADDED Requirements

### Requirement: Guides describe Studio only
`README.md`, the user, developer, and credentials guides, `docs/runbook.md`, and `F22` SHALL describe Studio (port `8000`, `/healthz`, `/api/v1/auth/google/callback`) and SHALL NOT tell readers to use Streamlit or its settings. The user guide, developer guide, and runbook SHALL follow `docs/templates/guide.md` (`M16-03`).

#### Scenario: No Streamlit instructions
- **WHEN** a reader follows a guide
- **THEN** no step names Streamlit, port `8501`, `AUTH_COOKIE_SECRET`, `AUTH_REDIRECT_URI`, `/oauth2callback`, or `secrets.toml`
- **Tests:** `tests/test_m16_03_guides.py::test_guide_describes_studio_only`

#### Scenario: Guides follow the template
- **WHEN** a reader opens the user guide, developer guide, or runbook
- **THEN** it starts with a reference bar and has a Quick Summary, a Mermaid diagram, and a troubleshooting table
- **Tests:** `tests/test_m16_03_guides.py::test_guide_follows_the_template`

#### Scenario: ADR-014 superseded
- **WHEN** a reader opens `ADR-014` or the ADR index
- **THEN** both show `Superseded by ADR-036`
- **Tests:** `tests/test_m16_03_guides.py::test_adr_014_is_superseded_by_adr_036`
