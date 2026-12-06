# access Delta Specification

## ADDED Requirements

### Requirement: Invite redemption authenticates existing accounts and never lowers roles
The system SHALL require proof of identity before `accept_workspace_invite` grants a membership to an email that already belongs to a user, SHALL NOT change an existing user's credentials during redemption, SHALL keep the higher of the existing and invited role, and SHALL report whether the caller authenticated so user interfaces open sessions only after authentication (`ADR-037`, `F01`).

#### Scenario: Existing account without valid proof fails closed
- **WHEN** `accept_workspace_invite` targets an email that already has a user and the caller supplies neither a matching `authenticated_email` nor that user's current password
- **THEN** the call fails with `PermissionError`, the user's stored password hash is unchanged, and no membership is created
- **Tests:** `tests/test_h1_01_invite_redemption_auth.py::test_existing_account_without_proof_keeps_credentials`

#### Scenario: Existing account with valid proof joins without credential change
- **WHEN** the caller supplies the user's current password or an `authenticated_email` equal to the invited email
- **THEN** the membership is created with `authenticated=True`, `accepted_at` is stamped, and the stored password hash is unchanged
- **Tests:** `tests/test_h1_01_invite_redemption_auth.py::test_existing_account_with_valid_proof_joins_without_credential_change`

#### Scenario: Redemption never demotes an existing member
- **WHEN** an existing `admin` or `editor` of the workspace redeems an invite for a lower role
- **THEN** the membership keeps the existing higher role
- **Tests:** `tests/test_h1_01_invite_redemption_auth.py::test_redemption_never_demotes_existing_member`

#### Scenario: New account still redeems with or without a password
- **WHEN** the invited email has no user and the caller supplies a password
- **THEN** the user is created with that password and `authenticated=True`; without a password the user is created with `authenticated=False`
- **Tests:** `tests/test_h1_01_invite_redemption_auth.py::test_new_account_redeems_with_or_without_password`
