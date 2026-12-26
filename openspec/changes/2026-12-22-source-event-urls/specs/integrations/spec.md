# integrations Delta Specification

## ADDED Requirements

### Requirement: App events hold no credential
A `settings.changed` event of a connected app SHALL show addresses as scheme, host and port, and SHALL mask sensitive values. `settings_changed` SHALL list the names of the settings that changed.

#### Scenario: App address with a token
- **WHEN** an admin saves an app whose address has a token in its path or query, and then changes only the query
- **THEN** no event and no outgoing webhook body holds the token, and the second event lists the address in `settings_changed`
- **Slice:** S2
- **Tests:** `tests/test_source_event_urls.py::test_app_events_and_webhook_bodies_hold_no_url_credential`, `tests/test_source_event_urls.py::test_app_address_under_any_name_is_masked`

#### Scenario: Sensitive value
- **WHEN** an app is saved with a sensitive value, also a nested one
- **THEN** the event shows `hidden` for it
- **Slice:** S2
- **Tests:** `tests/test_source_event_urls.py::test_saved_app_event_masks_sensitive_values`, `tests/test_source_event_urls.py::test_app_address_under_any_name_is_masked`

#### Scenario: New plugin setting
- **WHEN** a plugin gets a setting that events show as it is
- **THEN** a test fails until a person puts its name on the reviewed list
- **Slice:** S2
- **Tests:** `tests/test_source_event_urls.py::test_each_plugin_setting_shown_in_events_is_reviewed`

### Requirement: A saved AI app address that is refused stops the work cleanly
An AI app address with no scheme, a malformed host or port, or an `@` after its host SHALL be refused with a fixed text. The text SHALL name the cause and the repair, and SHALL NOT repeat the address.

#### Scenario: Run with an address saved earlier
- **WHEN** a run starts, or a chat starts the research or the scoring of a run, and the saved AI app address is refused
- **THEN** the run fails with one `run.failed` event, and the next run of the campaign can start
- **AND** a run that a chat asks to score while it is still queued stays queued; the next research takes it and ends it
- **Slice:** S4
- **Tests:** `tests/test_source_event_urls.py::test_run_with_a_refused_ai_app_address_fails_and_frees_the_campaign`, `tests/test_source_event_urls.py::test_research_from_a_chat_with_a_refused_ai_app_address_frees_the_campaign`, `tests/test_source_event_urls.py::test_scoring_from_a_chat_with_a_refused_ai_app_address_ends_the_run`, `tests/test_source_event_urls.py::test_refused_ai_app_address_is_not_repeated`

#### Scenario: Draft check with an address saved earlier
- **WHEN** a person starts the check of a draft and the saved AI app address is refused
- **THEN** the check is refused with the same text, and the draft keeps the status `draft`
- **Slice:** S4
- **Tests:** `tests/test_source_event_urls.py::test_check_with_a_refused_ai_app_address_leaves_the_draft_open`

#### Scenario: Import of a draft with an address saved earlier
- **WHEN** a person imports a draft with the AI check and the saved AI app address is refused
- **THEN** the import is refused with the same text before anything is stored
- **Slice:** S5
- **Tests:** `tests/test_source_event_urls.py::test_import_with_a_refused_ai_app_address_writes_nothing`
