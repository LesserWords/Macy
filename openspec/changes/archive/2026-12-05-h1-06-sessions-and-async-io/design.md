# Design — `H1-06` Session & Async I/O Hardening

> **Reference:** [H1 plan](../../../../docs/plans/H1.md#h1-06) · [ADR-040](../../../../docs/adr/ADR-040-unified-identity-and-oauth-authorization-server.md) §2 · issue #38

```mermaid
flowchart LR
    Login["POST /api/v1/auth/login"] --> Create["services.create_user_session\n(raw token → SHA-256 → user_sessions)"]
    Create --> Cookie["macy_session (HttpOnly, SameSite=Lax, Secure outside local)"]
    Cookie --> Resolve["get_current_user → services.resolve_user_session"]
    Logout["POST /logout"] --> End["services.end_user_session"]
    Pw["set_local_password"] --> EndAll["revoke every session of the user"]
```

- Opaque tokens instead of signed cookies: revocation needs a server lookup anyway, and no signing key means no key reuse.
- Session rows have no `workspace_id`; `test_tenant_scoping` exempts the three session functions. Workspace access is still checked per request by `require_member`, so member removal applies at once.
- Off-loop: `run_in_threadpool` around each verifier call and each provider services call. A structural test forbids direct `services.x(...)` calls inside provider `async def` methods.
- Secure cookies are not sent back over plain HTTP; production tests use `https://testserver`.

## Red Evidence

```text
FAILED test_session_cookies_are_secure_outside_local[production-True]  (500: no signing secret)
FAILED test_app_encryption_key_cannot_forge_a_session
FAILED test_logout_ends_the_session
FAILED test_password_change_ends_existing_sessions
FAILED test_mcp_bearer_verification_runs_off_the_event_loop
FAILED test_oauth_provider_calls_services_off_the_event_loop
```
