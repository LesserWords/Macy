# integrations Delta Specification

## ADDED Requirements

### Requirement: Plugin credentials are secrets
Each plugin setting that holds a credential SHALL be a `SecretStr`. The system SHALL store its value only in the encrypted `secrets` column. No API answer, event or webhook body SHALL hold the value.

#### Scenario: Admin saves Search Console credentials
- **WHEN** an admin saves them, as secrets or among the settings
- **THEN** they are encrypted, a viewer sees only that they are set, and no event or webhook body holds them
- **Slice:** S1
- **Tests:** `tests/test_plugin_credentials.py::test_saved_credentials_are_encrypted_and_never_shown`

#### Scenario: Token exchange
- **WHEN** a stored Search Console app is tested
- **THEN** the request to Google holds the decrypted credentials
- **Slice:** S1
- **Tests:** `tests/test_plugin_credentials.py::test_token_exchange_sends_the_stored_credentials`

#### Scenario: Credential still in settings
- **WHEN** a row holds a credential in `settings`
- **THEN** the app list hides it, and the next save encrypts it
- **Slice:** S1
- **Tests:** `tests/test_plugin_credentials.py::test_credential_in_a_stored_setting_is_not_shown_and_is_kept_on_save`, `tests/test_plugin_credentials.py::test_encrypted_value_wins_over_a_setting_on_save`

#### Scenario: Another plugin or a removed plugin
- **WHEN** an admin selects another plugin for the port, or the plugin of a row is not installed
- **THEN** the app list, the event and the new row hold no credential of the earlier plugin
- **Slice:** S1
- **Tests:** `tests/test_plugin_credentials.py::test_another_plugin_takes_over_no_credential`

#### Scenario: Refused save
- **WHEN** a save has a wrong type or an unknown field
- **THEN** the error names the field and does not repeat its value
- **Slice:** S1
- **Tests:** `tests/test_plugin_credentials.py::test_refused_settings_are_named_without_their_values`

#### Scenario: Refused address
- **WHEN** a save, Test connection or a plugin refuses an address in the settings
- **THEN** the error names the setting, or the kind of problem, and does not repeat the address
- **Slice:** S1
- **Tests:** `tests/test_plugin_credentials.py::test_refused_address_is_named_by_its_setting_only`, `tests/test_safe_http.py::test_malformed_address_is_not_repeated`

#### Scenario: Direct store
- **WHEN** engine code stores an app with settings that the plugin refuses
- **THEN** nothing is stored, and the error names the field only
- **Slice:** S1
- **Tests:** `tests/test_plugin_credentials.py::test_direct_store_refuses_settings_that_the_plugin_refuses`

#### Scenario: Stored settings that the plugin refuses
- **WHEN** Test connection, a run or a plugin reads them
- **THEN** the error names the field and does not repeat its value, and the app list shows only declared settings
- **Slice:** S1
- **Tests:** `tests/test_plugin_credentials.py::test_stored_settings_that_a_plugin_refuses_are_named_without_their_values`, `tests/test_plugin_credentials.py::test_failed_run_names_a_refused_setting_without_its_value`, `tests/test_plugin_credentials.py::test_text_that_a_plugin_writes_about_a_setting_is_not_repeated`

#### Scenario: Clear a credential
- **WHEN** an admin sends `null` for a credential in `secrets`
- **THEN** the stored value is removed, and an empty text keeps it
- **Slice:** S1
- **Tests:** `tests/test_plugin_credentials.py::test_null_clears_a_credential_and_an_empty_text_keeps_it`

#### Scenario: Preset and inherited app
- **WHEN** a parent app has a credential in `settings`
- **THEN** no app list shows it, and a preset stores it encrypted
- **Slice:** S1
- **Tests:** `tests/test_plugin_credentials.py::test_preset_and_inherited_app_show_no_stored_credential`

#### Scenario: Plugin with an untyped credential
- **WHEN** a plugin has a text field with a credential-like name, or with the schema format `password`, that is not a `SecretStr`
- **THEN** the save names the field and stores nothing, and the app list hides a value stored before, unless the plugin lists the name in `plain_settings` (a `password` format has no exception)
- **Slice:** S1
- **Tests:** `tests/test_plugin_credentials.py::test_plugin_with_an_untyped_credential_is_not_saved`, `tests/test_plugin_credentials.py::test_credential_fields_of_all_plugins_are_secrets`

#### Scenario: Credential name in an error report
- **WHEN** an error report holds a value under a credential-like name
- **THEN** the value is redacted before the report leaves the process
- **Slice:** S1
- **Tests:** `tests/test_observability.py::test_scrub_plugin_credentials`

### Requirement: Operator command encrypts stored credentials
`macy encrypt-credentials` SHALL move each credential from `settings` to `secrets`, one transaction per row. It SHALL NOT print a value.

#### Scenario: Run and repeat
- **WHEN** the operator runs the command two times
- **THEN** the first run moves the values, a value already in `secrets` wins, and the second run changes nothing
- **Slice:** S1
- **Tests:** `tests/test_plugin_credentials.py::test_encrypt_credentials_moves_values_once`

#### Scenario: Pocket
- **WHEN** the operator runs the command in a Pocket container
- **THEN** it uses the key in the Pocket secrets file, and without a key it stops and creates none
- **Slice:** S1
- **Tests:** `tests/test_plugin_credentials.py::test_encrypt_credentials_reads_the_pocket_key_file`, `tests/test_plugin_credentials.py::test_encrypt_credentials_creates_no_pocket_key`

#### Scenario: Check
- **WHEN** the operator uses `--check`
- **THEN** the command lists workspace, port, plugin and field names, changes nothing, and ends with code 1 if it finds a row
- **Slice:** S1
- **Tests:** `tests/test_plugin_credentials.py::test_encrypt_credentials_moves_values_once`

#### Scenario: Row that cannot change
- **WHEN** a row has secrets of an unknown key, or its plugin is not installed
- **THEN** the command names the row and the error type, does not change it, goes on with the other rows and ends with code 1
- **Slice:** S1
- **Tests:** `tests/test_plugin_credentials.py::test_encrypt_credentials_reports_a_row_it_cannot_change`

#### Scenario: Untyped credential of a plugin
- **WHEN** a row holds a value in a credential-like setting that the plugin does not type as `SecretStr`
- **THEN** the command, also with `--check`, names the setting, does not change the row and ends with code 1
- **Slice:** S1
- **Tests:** `tests/test_plugin_credentials.py::test_encrypt_credentials_reports_an_untyped_credential`

#### Scenario: Read before and after
- **WHEN** a plugin reads its credential before and after the move
- **THEN** it gets the same value, and one event holds the port, the plugin and the field names
- **Slice:** S1
- **Tests:** `tests/test_plugin_credentials.py::test_plugin_reads_a_credential_before_and_after_the_move`

#### Scenario: Settings that the plugin refuses
- **WHEN** a row has an undeclared setting or a wrong value
- **THEN** the command names the field, does not change the row and ends with code 1
- **Slice:** S1
- **Tests:** `tests/test_plugin_credentials.py::test_encrypt_credentials_names_settings_that_the_plugin_refuses`

#### Scenario: No instance key
- **WHEN** the operator runs the command without `APP_ENCRYPTION_KEY`
- **THEN** no row changes and the command ends with code 1
- **Slice:** S1
- **Tests:** `tests/test_plugin_credentials.py::test_encrypt_credentials_without_a_key_changes_nothing`
