## ADDED Requirements

### Requirement: OAuth 2.1 + PKCE S256 + RFC 9728 + Safe RFC 7591 on streamable-http
`streamable-http` MCP SHALL return `401` with `WWW-Authenticate` referencing `/.well-known/oauth-protected-resource` (RFC 9728), serve RFC 8414 authorization server metadata, accept RFC 7591 registrations only for HTTPS public hosts or loopback (`localhost`/`127.0.0.1`) redirect URIs, require PKCE `S256`, and execute tools as the authenticated user (`ADR-038`).

#### Scenario: Discovery, safe DCR, PKCE S256 enforcement, and end-to-end tool call
- **WHEN** a client discovers `/.well-known/oauth-protected-resource`, registers a loopback or HTTPS callback, completes `/authorize` + `/oauth/consent` + `/token` with PKCE `S256`, and calls `macy_list_workspaces`
- **THEN** arbitrary HTTP, private LAN IP, and `javascript:` redirect URIs are rejected at registration, non-`S256` or mismatched `code_verifier` exchanges fail, and the valid OAuth Bearer token executes `macy_list_workspaces` (`200`)
