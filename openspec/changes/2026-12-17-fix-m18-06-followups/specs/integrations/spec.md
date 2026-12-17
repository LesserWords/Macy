# integrations Delta Specification

## ADDED Requirements

### Requirement: The CLI saves integrations through the service
`macy integrations set` SHALL save every port through `services.save_integration`, so the CLI applies the admin role check and the URL checks of the REST route (#209).

#### Scenario: Editor on the CLI
- **WHEN** an `editor` runs `macy integrations set --port llm`
- **THEN** the command exits non-zero and stores nothing
- **Slice:** S5
- **Tests:** `tests/test_m18_06_llm_local.py::test_cli_editor_cannot_set_any_port`

#### Scenario: Metadata URL on the CLI
- **WHEN** an admin runs `macy integrations set --port llm` with a cloud-metadata base URL
- **THEN** the command exits non-zero and stores nothing
- **Slice:** S5
- **Tests:** `tests/test_m18_06_llm_local.py::test_cli_refuses_metadata_url_on_llm`
