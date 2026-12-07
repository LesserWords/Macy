# ADR-040: Unified Identity — One Sign-In Service and OAuth Authorization Server in the Studio API

**Status:** Accepted (2026-12-05) · **Date:** 2026-12-05 · **Deciders:** Product owner
**Related:** features `F01`, `F19`, `F21`, `F22`, `ADR-013`, `ADR-030`, `ADR-036`, `ADR-037`, `ADR-038`, `ADR-041` · Issue #38

> **Reference:** [ADR-036](ADR-036-marketing-studio-react-fastapi.md) · [ADR-038](ADR-038-remote-mcp-oauth21-and-user-tokens.md) · [ADR-041](ADR-041-studio-serving-topology.md) · [H1 Plan](../plans/H1.md#h1-03)

## Context
Macy has three sign-in surfaces that do not share code or sessions:

| Surface | Methods | Session |
|---|---|---|
| Streamlit `app.py` | Google OIDC (`streamlit[auth]`) + local PBKDF2 | Streamlit session state |
| FastAPI `engine/api/routes_auth.py` | Local PBKDF2 only | Signed stateless cookie, 24 h, no server-side revocation |
| MCP `/oauth/consent` (`engine/mcp/oauth.py`) | Local PBKDF2 + workspace slug, typed into the consent form | None; one-shot form |

Results:
1. A Google-only user cannot authorize a Claude or ChatGPT connector, because the consent form accepts only a local password.
2. The consent form collects a password inside the MCP container, which is a second password entry point to audit.
3. A signed-out or removed member keeps a valid Studio cookie until it expires.
4. `M16-03` removes Streamlit, so Google sign-in has no home after that.

## Options considered
| Option | Complexity | Fit |
|---|---|---|
| **A. One sign-in service in `engine/api/` (Google OIDC + local PBKDF2) with server-side sessions. The OAuth 2.1 authorization server mounts in the Studio API and uses the Studio session for consent. The MCP container is a resource server only.** (recommended) | Medium | One password form, one session store, Google users can connect AI clients, revocation works |
| B. Keep the authorization server in the MCP container and add Google OIDC there | Medium | Two login UIs and two session models to maintain and audit |
| C. Delegate to an external IdP (Auth0, Keycloak) | High | Rejected in `ADR-038` (breaks self-contained deploys) |

## Decision
Select **Option A**.

```mermaid
flowchart LR
    Browser["Marketer Browser"] -->|"Google OIDC or password"| Studio["Studio API (engine/api)\n/api/v1/auth, /oauth/*"]
    Studio --> Sessions[("sessions table\n(revocable)")]
    Client["Claude / ChatGPT"] -->|"/oauth/authorize (PKCE)"| Studio
    Studio -->|"consent uses current session"| Browser
    Client -->|"Bearer token"| MCP["MCP container\n/mcp + RFC 9728 metadata"]
    MCP -->|"verify token (DB)"| Svc["engine.services"]
```

1. **Sign-in:** `engine/api/` owns Google OIDC and local PBKDF2 sign-in. Streamlit keeps its own sign-in until `M16-03` and is then removed.
2. **Sessions:** Store sessions server-side (opaque ID in an HttpOnly cookie, hashed in Postgres). Sign-out, member removal, and password change end the session at once (`H1-06`).
3. **Authorization server:** Mount the RFC 8414 / RFC 7591 / OAuth 2.1 routes and `/oauth/consent` in the Studio API. Consent requires a Studio session, shows the client name and redirect host (`H1-05`), and never collects a password.
4. **Resource server:** The MCP container serves `/mcp` and `/.well-known/oauth-protected-resource` only. Its metadata names the Studio origin as the authorization server. Token checks read `user_mcp_tokens` / OAuth tables through `engine.services`, as today.
5. **Personal access tokens (`macy_pat_...`)** stay unchanged.

## Consequences
- Easier: One password form and one session model to secure; Google users can connect AI clients; consent phishing defences live in one place.
- Harder: The Studio API must run in the Team and production stacks before `M16-03` (see `ADR-041`); OAuth routes move between containers in `H1-04`.

## Revisit when
An enterprise customer requires SAML, SCIM, or an external authorization server.

## Action items
- [x] `H1-04` — Mount the authorization server in the Studio API; MCP keeps `/mcp` + RFC 9728 metadata; fix issuer derivation
- [x] `H1-05` — Session-based consent showing client identity and redirect host
- [x] `H1-06` — Server-side revocable sessions (`user_sessions`; sign-out and password change end them; member removal takes effect on the next request because every service checks membership)
- [x] Google OIDC in `engine/api/` — `M15-05` (owner decision 2026-12-06, exit-review A1)
- [x] `M16-03` — Remove Streamlit sign-in with `app.py` (#80; one login rate-limit store)
