# Design — `M15-05` Google sign-in in the Studio API

## Flow

```mermaid
sequenceDiagram
    participant B as Browser
    participant S as Studio API
    participant G as Google
    B->>S: GET /api/v1/auth/google/start?next=
    S->>B: 302 to Google + flow cookie (state, nonce, PKCE verifier, next)
    B->>G: Sign in, consent
    G->>B: 302 /api/v1/auth/google/callback?code&state
    B->>S: callback + flow cookie
    S->>G: POST token endpoint (code, verifier, client secret)
    G->>S: ID token
    S->>S: Verify JWKS signature, iss, aud, exp, nonce, email_verified
    S->>B: Session + CSRF cookies, 302 to next or /studio/
```

## Decisions

1. **No new library.** `httpx` and `joserfc` are already installed (through `mcp` and `streamlit[auth]`). `pyproject.toml` lists them under `ui` so they stay after `M16-03`.
2. **Flow state in a cookie.** `state`, `nonce`, the PKCE verifier, and `next` go in one `HttpOnly`, `SameSite=Lax` cookie on path `/api/v1/auth/google`, valid for 10 minutes. The callback deletes it. No server-side table.
3. **Existing users only.** The callback looks up the verified email. An unknown email gets `login_error=google_no_account` and no session. Sign-in does not create users or memberships.
4. **Same session.** Success calls `services.create_user_session`, the same revocable session as password sign-in (`H1-06`).
5. **`next` allow-list.** Only `/oauth/consent?request_id=…` is kept, as in the SPA `safeNext`. Anything else goes to `/studio/`.
6. **Callback origin.** `resolve_issuer` gives the public origin (`ADR-041` §5). Without it, Google sign-in stays off, so no callback URL is guessed.

## Threat Model

- **Trust boundary:** browser ↔ Studio API ↔ Google (HTTPS).
- **Assets:** Studio sessions, OAuth consent for AI connectors.
- **Abuse cases:**
  - Login CSRF or code injection → `state` must match the flow cookie; PKCE binds the code to the verifier.
  - ID token replay or a token for another app → `nonce`, `aud`, `iss`, `exp`, and the signature are checked.
  - Unverified Google email takes over a local account → `email_verified` must be true.
  - Open redirect through `next` → allow-list (Decision 5).
  - Unknown Google account gets access → no account creation (Decision 3).
