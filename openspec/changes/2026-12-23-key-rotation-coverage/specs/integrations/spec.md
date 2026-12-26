# integrations Delta Specification

## ADDED Requirements

### Requirement: Key rotation covers all values under the instance key
`macy rotate-key` SHALL re-encrypt each stored value under the instance key: integration secrets and webhook secrets. It SHALL do this in one transaction. It SHALL take the keys only from the configured list and encrypt with the first one. It SHALL exit with an error when a value stays under an earlier key, or when values are stored and none needed an earlier key.

#### Scenario: Earlier key removed
- **WHEN** the command ends without an error and the earlier key is removed
- **THEN** a webhook delivery is signed with the same secret as before
- **Slice:** S1
- **Tests:** `tests/test_key_rotation_coverage.py::test_webhook_is_signed_with_its_secret_after_the_earlier_key_is_removed`

#### Scenario: Webhook secret that no current key opens
- **WHEN** the command finds such a secret
- **THEN** it names the webhook by its id, does not change that row, rotates the others and exits with an error
- **Slice:** S1
- **Tests:** `tests/test_key_rotation_coverage.py::test_webhook_secret_that_no_key_opens_is_named_by_id`

#### Scenario: One workspace
- **WHEN** the command gets `--workspace-id`
- **THEN** it changes only the webhooks of that workspace
- **Slice:** S1
- **Tests:** `tests/test_key_rotation_coverage.py::test_rotation_of_one_workspace_keeps_the_others`

#### Scenario: New encrypted column
- **WHEN** a migration adds a binary column, or a module starts to encrypt, and it is not on the reviewed list
- **THEN** a test fails until a person decides if key rotation covers it. The column test sees only `bytea` columns of the schema `public`
- **Slice:** S1
- **Tests:** `tests/test_key_rotation_coverage.py::test_each_binary_column_is_reviewed_for_key_rotation`, `tests/test_key_rotation_coverage.py::test_each_module_that_encrypts_is_reviewed_for_key_rotation`

#### Scenario: Failure during a rotation
- **WHEN** the command cannot write one of the values, or waits more than 10 seconds for a lock
- **THEN** no value changes, and it exits with an error that shows no key
- **Slice:** S1
- **Tests:** `tests/test_key_rotation_coverage.py::test_rotation_that_fails_changes_nothing`

#### Scenario: Save during a rotation
- **WHEN** an admin saves an app while the command runs
- **THEN** the save waits for the command, and the saved secret is kept
- **Slice:** S1
- **Tests:** `tests/test_key_rotation_coverage.py::test_save_during_a_rotation_is_kept`

#### Scenario: Configured key list
- **WHEN** the command runs and the key list is in `APP_ENCRYPTION_KEY` or in the Pocket file
- **THEN** it encrypts with the first key of that list, and the values open with that key alone
- **Slice:** S1
- **Tests:** `tests/test_key_rotation_coverage.py::test_rotation_uses_the_configured_key_list`

#### Scenario: One configured key
- **WHEN** the command runs and the list has fewer than two different keys
- **THEN** it changes nothing, asks for two keys and exits with an error
- **Slice:** S1
- **Tests:** `tests/test_key_rotation_coverage.py::test_rotation_needs_two_configured_keys`

#### Scenario: Nothing stored
- **WHEN** the command finds no stored value
- **THEN** it shows a count of 0 for apps and webhooks, does not say that a key can be removed, and exits without an error
- **Slice:** S1
- **Tests:** `tests/test_key_rotation_coverage.py::test_rotation_without_a_stored_value_does_not_say_that_all_values_open`

#### Scenario: New key in the wrong place
- **WHEN** each value that a key opens already opens with the first key, also when other values are skipped
- **THEN** the command says so and exits with an error
- **Slice:** S1
- **Tests:** `tests/test_key_rotation_coverage.py::test_rotation_with_the_new_key_in_the_wrong_place_is_an_error`

#### Scenario: Wrong value
- **WHEN** a key or the workspace id is not valid
- **THEN** the command exits with an error that shows no key
- **Slice:** S1
- **Tests:** `tests/test_key_rotation_coverage.py::test_wrong_value_shows_no_key`

#### Scenario: No database
- **WHEN** the command cannot connect to the database
- **THEN** it says to check the database, and shows no part of its address
- **Slice:** S1
- **Tests:** `tests/test_key_rotation_coverage.py::test_rotation_without_a_database_says_to_check_the_database`

#### Scenario: Key as an argument
- **WHEN** the command gets a key as an argument after its name
- **THEN** it refuses the argument and does not show it
- **Slice:** S1
- **Tests:** `tests/test_key_rotation_coverage.py::test_key_as_an_argument_is_refused_and_not_shown`

#### Scenario: Interrupt
- **WHEN** the operator interrupts the command
- **THEN** no value changes, the code is 130 and no error report is sent
- **Slice:** S1
- **Tests:** `tests/test_key_rotation_coverage.py::test_interrupted_rotation_ends_without_an_error_report`

#### Scenario: Preset during a rotation
- **WHEN** an admin applies a preset
- **THEN** the apps are written in the order in which the command locks them
- **Slice:** S1
- **Tests:** `tests/test_key_rotation_coverage.py::test_preset_writes_its_apps_in_the_order_of_the_rotation`

#### Scenario: Apps removed during a rotation
- **WHEN** an admin replaces own apps with the apps of a parent workspace
- **THEN** the apps are removed in the order in which the command locks them
- **Slice:** S1
- **Tests:** `tests/test_key_rotation_coverage.py::test_removal_of_apps_takes_its_locks_in_the_order_of_the_rotation`

### Requirement: Credential move follows the rules of the rotation
`macy encrypt-credentials` SHALL encrypt with the first key of the configured list. It SHALL lock each row that it changes. It SHALL NOT show an instance key.

#### Scenario: Move and rotation at the same time
- **WHEN** one of the two commands holds an app that the other one needs
- **THEN** the other command waits, no value is lost, and all values open with the first key
- **Slice:** S1
- **Tests:** `tests/test_key_rotation_coverage.py::test_move_of_credentials_during_a_rotation_loses_no_value`

#### Scenario: Move with a wrong key
- **WHEN** the first key of the list is not valid
- **THEN** the command names the row and the error type, changes nothing and shows no key
- **Slice:** S1
- **Tests:** `tests/test_key_rotation_coverage.py::test_move_of_credentials_with_a_wrong_key_shows_no_key`

### Requirement: Error reports hide instance keys
An error report SHALL NOT hold an instance key, in a named field or in a text.

#### Scenario: Key in a report
- **WHEN** a report has a key in a field or in an argument
- **THEN** the key is replaced before the report is sent
- **Slice:** S1
- **Tests:** `tests/test_key_rotation_coverage.py::test_error_report_shows_no_instance_key`

### Requirement: An unreadable app secret can be replaced
When no current key opens the saved secrets of an app, the system SHALL accept a save that sets or clears each secret field. A new value can come in `secrets` or in `settings`, and `null` in `secrets` clears a field. It SHALL refuse any other save, name the fields, and keep the saved value.

#### Scenario: Key lost
- **WHEN** an admin saves such an app
- **THEN** new secrets replace the saved value, and a save without all secret fields changes nothing
- **Slice:** S2
- **Tests:** `tests/test_key_rotation_coverage.py::test_app_with_an_unreadable_secret_takes_new_secrets`, `tests/test_key_rotation_coverage.py::test_unreadable_app_with_two_secrets_needs_both`, `tests/test_key_rotation_coverage.py::test_unreadable_app_takes_each_form_of_a_new_secret`

### Requirement: Commands use the stored key in Pocket mode
In Pocket mode, each `macy` command that uses the database SHALL read the key list from `.macy_secrets.json` when `APP_ENCRYPTION_KEY` is not set. It SHALL NOT create or change that file. `capabilities list`, a command that uses no database, and a command with `--stateless` or `--mock` SHALL need no key.

#### Scenario: Stored key
- **WHEN** an operator saves an app with `macy integrations set` in Pocket mode
- **THEN** the secret opens with the stored key
- **Slice:** S3
- **Tests:** `tests/test_key_rotation_coverage.py::test_command_in_pocket_mode_uses_the_stored_key`

#### Scenario: Missing key file
- **WHEN** a command that uses the database runs in Pocket mode, and the file does not exist
- **THEN** the command names the file, exits with an error and writes no file
- **Slice:** S3
- **Tests:** `tests/test_key_rotation_coverage.py::test_command_in_pocket_mode_without_the_key_file_creates_no_key`

#### Scenario: Command without the database
- **WHEN** a command such as `plugins list`, `test-sentry` or `import-draft --stateless` runs in Pocket mode without a key
- **THEN** it does its work and writes no file
- **Slice:** S3
- **Tests:** `tests/test_key_rotation_coverage.py::test_command_without_the_database_needs_no_key`

#### Scenario: Damaged key file
- **WHEN** Studio or a command that needs the key finds a key file that is damaged, empty or without a key
- **THEN** it names the file and the restore step in the runbook, shows no text of the file and does not change it
- **Slice:** S3
- **Tests:** `tests/test_key_rotation_coverage.py::test_damaged_key_file_is_named_with_the_way_back`

#### Scenario: Key in the environment
- **WHEN** a command runs, the key file cannot be read, and `APP_ENCRYPTION_KEY` is set
- **THEN** the command uses that key and does not read the file
- **Slice:** S3
- **Tests:** `tests/test_key_rotation_coverage.py::test_key_in_the_environment_needs_no_key_file`
