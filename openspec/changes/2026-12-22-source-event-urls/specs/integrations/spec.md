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
