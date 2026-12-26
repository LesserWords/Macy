# access Delta Specification

## ADDED Requirements

### Requirement: Abuse-case contracts for tenant isolation and credential writers
The test suite SHALL deny every public workspace service to a member of another workspace before any work, and SHALL fail when a service that writes a password hash, token, invite, or OAuth grant has no proof kind in `CREDENTIAL_WRITERS` (`ADR-037`, `F01`, `F21`).

#### Scenario: Cross-tenant call
- **WHEN** the owner of workspace A calls any workspace action with workspace B's ID
- **THEN** the service raises `PermissionError`
- **Tests:** `tests/contracts/test_abuse_cases.py::test_member_of_a_cannot_act_on_workspace_b`

#### Scenario: New credential writer
- **WHEN** a new public service writes to a credential table and is not in `CREDENTIAL_WRITERS`
- **THEN** `test_every_credential_writer_is_classified` fails and names it
- **Tests:** `tests/contracts/test_abuse_cases.py::test_every_credential_writer_is_classified`

#### Scenario: Wrong secret
- **WHEN** a secret-proof writer gets a wrong token or password
- **THEN** it does not succeed
- **Tests:** `tests/contracts/test_abuse_cases.py::test_secret_writers_reject_a_wrong_secret`
