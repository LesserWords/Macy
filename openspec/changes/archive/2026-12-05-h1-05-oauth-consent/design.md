# Design — `H1-05` OAuth Consent Hardening

> **Reference:** [H1 plan](../../../../docs/plans/H1.md#h1-05) · [ADR-040](../../../../docs/adr/ADR-040-unified-identity-and-oauth-authorization-server.md) · [MCP guide](../../../../docs/MCP.md) · issue #38

```mermaid
sequenceDiagram
    participant C as AI client
    participant S as Studio (/oauth/*)
    participant B as Browser
    C->>S: GET /oauth/authorize (PKCE)
    S-->>B: 302 /oauth/consent?request_id
    alt no Studio session
        S-->>B: 302 /studio/?next=/oauth/consent?request_id
        B->>S: sign in, SPA returns to next
    end
    S-->>B: page: client name, redirect host, workspace list, CSRF token
    B->>S: POST /oauth/consent (session cookie + CSRF)
    S-->>C: 302 redirect_uri?code
```

- Consent lives in `engine/api/` because `engine.api` already imports `engine.mcp` (import-linter `acyclic_siblings`), and `ADR-040` puts sign-in in Studio.
- CSRF: double-submit. The page reads `macy_csrf` (or sets it) and puts it in a hidden field; POST compares both in constant time.
- `next` is accepted only when it matches `^/oauth/consent?request_id=[\w-]+$`, so it cannot redirect off-site.
- Replay: `rotate_oauth_tokens` stores the old hash in `previous_refresh_hash`. `load_oauth_refresh_token` revokes the grant when no active grant matches and the hash is the access, refresh, or previous refresh hash. No index: one row per grant, lookups only on a miss.
- Harness (`H2-04`): `approve_oauth_consent` moves to proof kind `session`; `load_oauth_refresh_token` is now a credential writer (`oauth-provider`).

## Red Evidence

```text
FAILED test_consent_shows_client_name_and_redirect_host
FAILED test_consent_without_session_sends_user_to_sign_in
FAILED test_consent_post_needs_matching_csrf_token
FAILED test_consent_errors_are_plain_400[unknown-request|not-a-member]
FAILED test_google_only_user_approves_with_studio_session
FAILED test_refresh_token_replay_revokes_the_grant
FAILED web safeNext › returns the OAuth consent path after sign-in
```
