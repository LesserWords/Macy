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

#### Scenario: New plugin field
- **WHEN** a registered plugin has a plain text field with a credential-like name
- **THEN** a test fails
- **Slice:** S1
- **Tests:** `tests/test_plugin_credentials.py::test_credential_fields_of_all_plugins_are_secrets`

### Requirement: Operator command encrypts stored credentials
`macy encrypt-credentials` SHALL move each credential from `settings` to `secrets`, one transaction per row. It SHALL NOT print a value.

#### Scenario: Run and repeat
- **WHEN** the operator runs the command two times
- **THEN** the first run moves the values, a value already in `secrets` wins, and the second run changes nothing
- **Slice:** S1
- **Tests:** `tests/test_plugin_credentials.py::test_encrypt_credentials_moves_values_once`

#### Scenario: Pocket
- **WHEN** the operator runs the command in a Pocket container
- **THEN** it uses the key in the Pocket secrets file
- **Slice:** S1
- **Tests:** `tests/test_plugin_credentials.py::test_encrypt_credentials_reads_the_pocket_key_file`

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
