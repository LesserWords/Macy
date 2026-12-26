# access Specification Delta

## ADDED Requirements

### Requirement: A new password has 12 to 256 characters
The system SHALL accept a new local password only when it has 12 to 256 characters and is not blank. First-boot setup, invite redemption for a new account, and `macy init` SHALL use this rule. Studio SHALL show the rule next to the password field in each locale.

#### Scenario: New password has another length
- **WHEN** a person sets a password with 11 or 257 characters, or with spaces only
- **THEN** the system writes nothing, and the API answers `400 PASSWORD_LENGTH` with the rule
- **Slice:** S1
- **Tests:** `tests/test_password_length.py::test_password_of_another_length_is_refused`, `tests/test_password_length.py::test_blank_password_is_refused`, `tests/test_password_length.py::test_setup_refuses_a_short_password`, `tests/test_password_length.py::test_invite_refuses_a_short_password_for_a_new_account`, `tests/test_password_length.py::test_cli_init_refuses_a_short_password`, `tests/test_password_length.py::test_setup_applies_the_limits`, `tests/test_password_length.py::test_invite_applies_the_limits`, `tests/test_password_length.py::test_cli_init_applies_the_limits`

#### Scenario: New password at a limit
- **WHEN** a person sets a password with 12 or 256 characters
- **THEN** the system accepts it
- **Slice:** S1
- **Tests:** `tests/test_password_length.py::test_password_at_a_limit_is_accepted`, `tests/test_password_length.py::test_setup_applies_the_limits`, `tests/test_password_length.py::test_invite_applies_the_limits`, `tests/test_password_length.py::test_cli_init_applies_the_limits`

#### Scenario: Password set before this rule
- **WHEN** a person with a password from before this rule signs in or redeems an invite
- **THEN** the password works
- **Slice:** S1
- **Tests:** `tests/test_password_length.py::test_account_with_an_older_password_signs_in_and_joins`

#### Scenario: `macy init` on a used database
- **WHEN** `macy init` runs on a database that has a workspace
- **THEN** it prints the reason and exits with 1
- **Slice:** S1
- **Tests:** `tests/test_password_length.py::test_cli_init_on_a_used_database_prints_the_reason`

#### Scenario: Studio shows the rule
- **WHEN** a person sets up Macy or opens an invite in English or Portuguese
- **THEN** the rule is next to the password field, and a refusal is explained in the same language
- **Slice:** S1
- **Tests:** `web/src/__tests__/OnboardingWizard.test.tsx`, `web/src/__tests__/Join.test.tsx`, `tests/e2e/test_j_team_invites.py::test_j_team_invite_redemption_and_editor_workflow`

#### Scenario: Refused password on the invite page
- **WHEN** the server refuses the password that a person typed on the invite page
- **THEN** Studio marks the password field as invalid, moves the focus to it, and explains the refusal in the language of the page
- **AND** the text does not say that an account exists, and the refusal goes away when the person types
- **Slice:** S1
- **Tests:** `web/src/__tests__/Join.test.tsx`, `tests/e2e/test_j_team_invites.py::test_j_team_invite_redemption_and_editor_workflow`

#### Scenario: `macy init` help
- **WHEN** a person reads `macy init --help`
- **THEN** the text of `--password` names the limits
- **Slice:** S1
- **Tests:** `tests/test_password_length.py::test_cli_init_help_names_the_limits`
