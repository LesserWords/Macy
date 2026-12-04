# M14-02: OAuth 2.1 + PKCE + RFC 9728 Metadata + RFC 7591 Dynamic Client Registration

## Why
Non-technical marketers connecting Claude.ai, Claude Desktop Custom Connectors, or ChatGPT cannot edit JSON configs or manage static `.env` secrets (`ADR-038`). They need standard OAuth 2.1 + PKCE + RFC 9728 Protected Resource Metadata discovery + RFC 7591 Dynamic Client Registration on `streamable-http` (`/mcp`), while keeping `stdio` and `--stateless` completely free of HTTP OAuth overhead.

## What Changes
1. Add `db/migrations/20261204000003_mcp_oauth21.sql` (`mcp_oauth_clients`, `mcp_oauth_grants`) and update `db/schema.sql`.
2. Add OAuth client registration, pending auth, single-use authorization code, refresh token rotation, and grant revocation functions in `engine/db.py` and `engine/services.py`.
3. Implement `MacyOAuthProvider` and `/oauth/consent` in `engine/mcp/oauth.py` over `mcp.server.auth`, enforcing HTTPS/loopback redirect URI allowlisting (blocking arbitrary HTTP, private LAN IPs, and `javascript:` URIs) and mandatory PKCE `S256`.
4. Mount RFC 9728 / RFC 8414 / RFC 7591 / OAuth 2.1 routes in `MacyMCPBundle.create_http_app` and verify `macy_oauth_...` Bearer tokens in `BearerAuthASGIMiddleware`.
5. Update `docs/MCP.md` in ~80% ASD-STE100 style with a sequence diagram and client walkthroughs.
