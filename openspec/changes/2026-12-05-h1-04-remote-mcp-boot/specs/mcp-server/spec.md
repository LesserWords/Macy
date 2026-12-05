# mcp-server Delta Specification

## ADDED Requirements

### Requirement: OAuth issuer comes from the public HTTPS origin
The system SHALL use `MCP_PUBLIC_URL`, else `https://$DOMAIN`, as the OAuth issuer, SHALL turn OAuth off when neither is set, and SHALL stop startup when the issuer is plain `http://` on a non-loopback host (`ADR-041`, `F21`).

#### Scenario: Domain-derived issuer
- **WHEN** only `DOMAIN=macy.example.com` is set
- **THEN** the issuer is `https://macy.example.com`
- **Tests:** `tests/test_h1_04_remote_mcp_boot.py::test_issuer_comes_from_public_https_origin`

#### Scenario: No public origin
- **WHEN** neither `MCP_PUBLIC_URL` nor `DOMAIN` is set
- **THEN** MCP answers `/mcp` with a plain `Bearer` challenge and serves no OAuth metadata
- **Tests:** `tests/test_h1_04_remote_mcp_boot.py::test_mcp_app_without_issuer_uses_tokens_only`

#### Scenario: Plain HTTP issuer
- **WHEN** `MCP_PUBLIC_URL` is `http://macy.example.com`
- **THEN** startup stops with an HTTPS error
- **Tests:** `tests/test_h1_04_remote_mcp_boot.py::test_plain_http_public_url_stops_startup`

### Requirement: Studio API is the authorization server; MCP is the resource server
The Studio API SHALL serve `/.well-known/oauth-authorization-server` and the OAuth endpoints under `/oauth/*`, and the MCP app SHALL serve only `/mcp`, `/healthz`, and RFC 9728 metadata that names the Studio issuer (`ADR-040`, `F21`).

#### Scenario: Authorization-server metadata
- **WHEN** a client reads `/.well-known/oauth-authorization-server` from Studio
- **THEN** the registration, authorization, and token endpoints are under `<issuer>/oauth/`
- **Tests:** `tests/test_h1_04_remote_mcp_boot.py::test_studio_api_is_the_authorization_server`

#### Scenario: MCP serves no authorization endpoints
- **WHEN** a client calls `/register` or the authorization-server metadata on the MCP app
- **THEN** the MCP app does not serve it
- **Tests:** `tests/test_h1_04_remote_mcp_boot.py::test_mcp_app_is_resource_server_only`

### Requirement: Production starts with per-user tokens only
The `streamable-http` server SHALL start in staging and production without `MCP_AUTH_TOKEN`, and SHALL still require `MCP_ACTOR_EMAIL` when a static token is set (`ADR-038`, `F21`).

#### Scenario: No static token
- **WHEN** `APP_ENV=production` and `MCP_AUTH_TOKEN` is unset
- **THEN** startup succeeds and only per-user tokens authenticate
- **Tests:** `tests/test_h1_04_remote_mcp_boot.py::test_production_boots_with_per_user_auth_only`
