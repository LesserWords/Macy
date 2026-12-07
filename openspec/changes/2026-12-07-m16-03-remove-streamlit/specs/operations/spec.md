# operations Delta Specification

## ADDED Requirements

### Requirement: No Streamlit runtime or separate sign-in
The repository SHALL NOT ship `app.py`, `.streamlit/`, the `streamlit` dependency, or the Streamlit sign-in (`engine/auth.py`, `/oauth2callback`, `AUTH_COOKIE_SECRET`, `AUTH_REDIRECT_URI`); Studio sign-in (`ADR-040`) SHALL be the only sign-in, with one login rate-limit store (`M16-03`).

#### Scenario: Streamlit removed
- **WHEN** an operator installs or builds Macy
- **THEN** no file, dependency, or Compose service brings in Streamlit
- **Tests:** `tests/test_m16_03_remove_streamlit.py::test_streamlit_is_gone`

#### Scenario: One sign-in service
- **WHEN** an operator configures sign-in
- **THEN** only Studio settings exist, and one module keeps login attempts
- **Tests:** `tests/test_m16_03_remove_streamlit.py::test_one_sign_in_service`

#### Scenario: Parity gate
- **WHEN** Streamlit is removed
- **THEN** every Streamlit page in the `M16` parity table has a merged Studio screen
- **Tests:** `tests/test_m16_03_remove_streamlit.py::test_every_streamlit_page_has_a_studio_home`
