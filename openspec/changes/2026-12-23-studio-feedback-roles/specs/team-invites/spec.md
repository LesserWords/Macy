## ADDED Requirements

### Requirement: The invite list holds only open invites
The invite list SHALL hold only invites that are not accepted, not revoked and not expired.

#### Scenario: Closed invites leave the list
- **WHEN** an invite is accepted, revoked or expired
- **THEN** the list does not hold it
- **Slice:** S1
- **Tests:** `tests/test_m16_01_admin_api.py::test_invite_list_holds_only_open_invites`
