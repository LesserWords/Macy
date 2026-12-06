# access Delta Specification

## ADDED Requirements

### Requirement: Google sign-in in the Studio API
The Studio API SHALL sign in an existing user with Google OpenID Connect (authorization code, PKCE `S256`, `state`, `nonce`). It SHALL open a session only when the ID token signature, issuer, audience, expiry, and nonce are valid, `email_verified` is true, and the email belongs to an existing user (`ADR-040`, `F01`).

#### Scenario: Existing user signs in with Google
- **WHEN** a user with an account completes Google sign-in
- **THEN** the API sets the session and CSRF cookies and redirects to `/studio/`, or to an allowed `/oauth/consent` link from `next`
- **Tests:** `tests/test_m15_05_google_sign_in.py::test_google_sign_in_opens_session`

#### Scenario: Invalid or unknown Google sign-in is refused
- **WHEN** the `state` does not match, the ID token is not valid, the email is not verified, or no user has the email
- **THEN** no session is set and the browser returns to `/studio/` with a sign-in error code
- **Tests:** `tests/test_m15_05_google_sign_in.py::test_google_sign_in_refuses_bad_flow`

#### Scenario: Sign-in screen shows Google only when configured
- **WHEN** `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, and a public origin are set
- **THEN** `/api/v1/auth/providers` reports Google and the sign-in screen shows **Continue with Google**; otherwise the start route returns 404
- **Tests:** `tests/test_m15_05_google_sign_in.py::test_google_provider_off_without_config`, `web/src/__tests__/SignIn.test.tsx`
