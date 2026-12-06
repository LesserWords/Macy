# Proposal

**Plan Item:** `M15-05` — Google sign-in in the Studio API
**Issue:** #27
**Features:** `F01`, `F19`
**ADRs:** `ADR-040`, `ADR-041`

## Why

`ADR-040` puts Google OIDC and password sign-in in `engine/api/`. Only the password half exists. A member who signs in with Google in Streamlit cannot open Studio and cannot approve an AI connector on `/oauth/consent`. `M16-03` removes Streamlit, so Google sign-in must live in the API first (exit-review finding A1). The product owner chose Google OAuth for sign-in on 2026-12-06.

## What Changes

- New routes `GET /api/v1/auth/google/start` and `GET /api/v1/auth/google/callback`: OpenID Connect authorization code flow with PKCE (`S256`), `state`, and `nonce`. The callback checks the ID token signature (Google JWKS), issuer, audience, expiry, nonce, and `email_verified`.
- A verified email that matches an existing user opens the same revocable server-side session as password sign-in. No account is created.
- New route `GET /api/v1/auth/providers` tells the sign-in screen which methods are on.
- The Studio sign-in screen shows **Continue with Google** when Google is configured, and a plain-language message when Google sign-in fails.
- Google sign-in is on only when `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, and a public origin (`MCP_PUBLIC_URL` or `DOMAIN`) are set. The callback URL is `<origin>/api/v1/auth/google/callback`.

## Out of Scope

- Creating accounts from a Google sign-in, or invite redemption with Google (invites keep the `H1-01` flow).
- Other identity providers (`ADR-038` rejects external IdPs).
- Removing Streamlit sign-in (`M16-03`).

## Capabilities

### New Capabilities
- None.

### Modified Capabilities
- `access`: Studio API Google sign-in.
