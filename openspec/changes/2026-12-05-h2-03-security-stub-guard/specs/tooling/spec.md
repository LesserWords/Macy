# tooling Delta Specification

## ADDED Requirements

### Requirement: Auth-check stubs in tests need a reasoned allowlist entry
The test suite SHALL fail when a test patches a guarded auth function (`require_member`, `_execute_require_member`, `require_role`, `_authorize`, `authenticate_local_user`, `verify_user_mcp_token`, `verify_oauth_access_token`, `load_oauth_authorization_code`, `load_oauth_refresh_token`) without an `ALLOWLIST` entry that gives a reason, and SHALL fail on stale entries (`ADR-018`, `F01`).

#### Scenario: New stub without entry
- **WHEN** a test patches `_authorize` and has no `ALLOWLIST` entry
- **THEN** `test_every_security_stub_is_allowlisted` fails and names the test

#### Scenario: Stale entry
- **WHEN** an `ALLOWLIST` entry names a test that no longer stubs a guarded function
- **THEN** `test_allowlist_entries_are_live_and_reasoned` fails

#### Scenario: Every stub form is found
- **WHEN** a stub uses a decorator, `patch.object`, a multi-line `monkeypatch.setattr`, or a dotted target string
- **THEN** the finder reports the enclosing test function
