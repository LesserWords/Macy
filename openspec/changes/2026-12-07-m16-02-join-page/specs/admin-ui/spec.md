# admin-ui Delta Specification

## ADDED Requirements

### Requirement: Studio join page with H1-01 rules
Studio SHALL redeem a `?invite=` link on a join page that shows the workspace, email, and role; a new account SHALL set a password or use Google with the invited email, and an existing account SHALL authenticate (session or password) before it joins (`ADR-037`, `H1-01`).

#### Scenario: New invitee sets a password
- **WHEN** a signed-out invitee with no account opens the link and joins without a password, then with a password
- **THEN** the first try returns `400` and the invite stays pending; the second creates the account, opens a session, and a reused link returns `400`
- **Tests:** `tests/test_m16_02_join_api.py::test_join_creates_account_with_password_and_signs_in`, `web/src/__tests__/Join.test.tsx`

#### Scenario: Existing account must authenticate
- **WHEN** another signed-in user, then a signed-out caller with a wrong password, tries to redeem an invite for an existing account
- **THEN** both get `403` and no membership is made; the invitee signed in as that email joins with the invited role
- **Tests:** `tests/test_m16_02_join_api.py::test_join_existing_account_must_authenticate`, `web/src/__tests__/Join.test.tsx`

#### Scenario: Google sign-in for the invited email
- **WHEN** an invitee with no account selects **Continue with Google** and Google verifies the invited email
- **THEN** Studio creates the account, adds the membership, and opens a session
- **Tests:** `tests/test_m16_02_join_api.py::test_join_with_google_for_invited_email`
