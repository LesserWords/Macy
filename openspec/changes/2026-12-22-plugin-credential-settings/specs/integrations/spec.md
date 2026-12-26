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

#### Scenario: Address with a user name, a password or a wrong port
- **WHEN** an admin saves an app that has such an address in a setting
- **THEN** nothing is stored, and the error names the setting and says what to correct
- **Slice:** S1
- **Tests:** `tests/test_plugin_credentials.py::test_address_with_a_user_part_or_a_bad_port_is_refused`, `tests/test_plugin_credentials.py::test_user_part_under_any_name_is_refused`

#### Scenario: Stored address with a user name or a password
- **WHEN** a viewer lists the apps and a row holds such an address
- **THEN** the answer has the address without them, and the form defaults and the events hold none
- **Slice:** S1
- **Tests:** `tests/test_plugin_credentials.py::test_viewer_sees_no_user_part_of_a_stored_address`, `tests/test_plugin_credentials.py::test_form_default_shows_no_user_part`, `tests/test_plugin_credentials.py::test_event_of_a_corrected_address_holds_no_user_part`

#### Scenario: Request that HTTP refuses
- **WHEN** a header or the address of an outgoing request is not valid, in a run or a publish
- **THEN** no request is sent, and no error, log line, event or report repeats the value
- **Slice:** S1
- **Tests:** `tests/test_safe_http.py::test_header_that_http_refuses_is_not_repeated`, `tests/test_plugin_credentials.py::test_run_repeats_no_part_of_a_refused_request`, `tests/test_plugin_credentials.py::test_publish_repeats_no_part_of_a_refused_request`

#### Scenario: Secret with a control character
- **WHEN** an admin saves a secret with a line break, a NUL or another control character, on any save path
- **THEN** nothing is stored, and the error names the setting and not the value
- **AND** one line break at the end is dropped first, and a setting in `multiline_secrets` keeps its lines
- **Slice:** S1
- **Tests:** `tests/test_plugin_credentials.py::test_secret_with_a_control_character_is_not_saved`, `tests/test_plugin_credentials.py::test_one_line_break_at_the_end_of_a_pasted_secret_is_dropped`, `tests/test_plugin_credentials.py::test_secret_that_has_lines_keeps_them`

#### Scenario: Key for a request header
- **WHEN** an admin saves a secret that the plugin lists in `header_secrets`
- **THEN** the spaces and line breaks around it are dropped, and a character that HTTP refuses is an error
- **AND** a secret that is not in the list keeps its spaces and characters
- **Slice:** S1
- **Tests:** `tests/test_plugin_credentials.py::test_key_for_a_header_is_saved_only_as_a_header_can_hold_it`, `tests/test_plugin_credentials.py::test_secret_that_no_header_holds_keeps_its_characters`

#### Scenario: AI key in the environment of the operator
- **WHEN** HTTP refuses the key of an AI app, and the key comes from the environment
- **THEN** the error names the environment variable that the operator must correct
- **Slice:** S1
- **Tests:** `tests/test_plugin_credentials.py::test_key_of_the_operator_is_corrected_in_the_environment`

#### Scenario: Stored AI key that HTTP refuses
- **WHEN** a run, **Test**, chat research, chat scoring or a draft import uses an AI app with such a key from an earlier save
- **THEN** it fails with a fixed text before a request, and no error, log line, event or report repeats the key
- **Slice:** S1
- **Tests:** `tests/test_plugin_credentials.py::test_stored_ai_key_that_http_refuses_is_not_repeated`, `tests/test_plugin_credentials.py::test_chat_work_with_a_stored_ai_key_that_http_refuses_ends_cleanly`

#### Scenario: Rule of a plugin that holds no value
- **WHEN** a plugin refuses a setting with a `SettingRule`
- **THEN** the error has the text of the rule, such as the providers that the keyword chain takes
- **Slice:** S1
- **Tests:** `tests/test_plugin_credentials.py::test_keyword_chain_says_which_providers_it_takes`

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

#### Scenario: Address that holds a user name or a password
- **WHEN** a row has such an address in a setting
- **THEN** the command, also with `--check`, names the setting, does not change the row and ends with code 1
- **Slice:** S1
- **Tests:** `tests/test_plugin_credentials.py::test_encrypt_credentials_reports_a_user_part_in_an_address`

#### Scenario: Credential that is an address
- **WHEN** a `SecretStr` setting holds an address with a user name and a password
- **THEN** the command moves it as each other credential
- **Slice:** S1
- **Tests:** `tests/test_plugin_credentials.py::test_encrypt_credentials_moves_a_credential_that_is_an_address`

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
- **THEN** the command says one time that the key is not set, changes no row and ends with code 1, and `--check` gives the same sign and lists the rows
- **Slice:** S1
- **Tests:** `tests/test_plugin_credentials.py::test_encrypt_credentials_without_a_key_changes_nothing`
