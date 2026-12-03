# ADR-038: Zero-JSON Remote MCP Onboarding via OAuth 2.1 (RFC 9728) & Per-User Tokens

**Status:** Proposed · **Date:** 2026-12-03 · **Deciders:** Product owner
**Related:** features `F01`, `F19`, `F21`, `ADR-013`, `ADR-027`, `ADR-037` · `docs/MCP.md`

## Context
[ADR-027](ADR-027-mcp-server.md) shipped a fail-closed dual-transport MCP server (`stdio` + `streamable-http`), but `streamable-http` currently uses a **single static** `MCP_AUTH_TOKEN` and **single pinned** `MCP_ACTOR_EMAIL` in `.env`, requiring manual JSON configuration in every client.

For non-technical marketers:
1. Editing `claude_desktop_config.json` or `mcp_config.json` is an adoption dead-end.
2. Modern AI clients (**Claude.ai / Claude Desktop Custom Connectors**, **ChatGPT**) mandate **OAuth 2.1 + PKCE + Protected Resource Metadata (RFC 9728)** and Dynamic Client Registration (RFC 7591) for remote MCP servers.
3. A shared static token prevents per-user RBAC enforcement (`admin` vs `editor` vs `viewer`), breaks audit attribution, and forces `.env` rotation whenever a team member leaves.

## Options considered
| Option | Complexity | Cost | Fit |
|---|---|---|---|
| **A. OAuth 2.1 Resource Server (`mcp.server.auth`, RFC 9728 + PKCE + DCR) backed by Macy login + per-user revocable Bearer PATs (`user_mcp_tokens`)** (chosen) | Medium | \$0 | Works out-of-the-box with Claude.ai/Desktop Custom Connectors AND Cursor/Antigravity/Claude Code; full per-user RBAC & revocation |
| B. Shared static `MCP_AUTH_TOKEN` in `.env` | Very Low | \$0 | Rejected by Claude.ai Custom Connectors; no per-user attribution or self-service revocation |
| C. Local `stdio` MCP installed on each marketer's laptop | High (support) | \$0 | Requires Python/`uv`/DB credentials on non-technical machines; unsupportable |

## Decision
Option **A**.
- **Per-User Token Store (`user_mcp_tokens` + `oauth_clients` / `oauth_codes` tables):** Store SHA-256 hashes of personal access tokens and OAuth 2.1 refresh/access tokens bound to `(user_id, workspace_id, scopes, expires_at, revoked_at)`. Raw tokens are shown once on creation and never persisted in plaintext.
- **OAuth 2.1 + RFC 9728 Discovery:** Expose `/.well-known/oauth-protected-resource`, `/.well-known/oauth-authorization-server`, dynamic client registration (`/oauth/register`), PKCE `/oauth/authorize` (reusing Macy's web login + consent screen), and `/oauth/token`.
- **Dual Verification in `engine/mcp/auth.py`:** Validate incoming `Authorization: Bearer <token>` against both OAuth 2.1 access tokens and per-user PATs via `TokenVerifier`, resolving the exact `user_id` and enforcing `ADR-037` RBAC on every tool call. Legacy static `MCP_AUTH_TOKEN` remains an opt-in fallback only for automated CI/smoke scripts.
- **Guided "Connect Your AI" UI Drawer:** Provide a 1-click HTTPS URL copy for Claude/ChatGPT (zero JSON), a personal token generator with 1-click config copy for Antigravity/Cursor, and plain-language marketing starter prompts.

## Consequences
- Easier: Marketers connect Macy to their AI assistant in ~60 seconds via standard browser login; revoking a departed employee immediately cuts off their MCP access.
- Harder: Introduces OAuth 2.1 endpoints that must be strictly tested for PKCE verification, redirect URI safety, token expiry, and fail-closed `401` responses.

## Revisit when
An external enterprise IdP (Auth0/Okta/Google Identity Platform) is adopted as the central Authorization Server for both Web and MCP.

## Action items
- [ ] `M14-01` — `user_mcp_tokens` migration, per-user PAT issuance/revocation services & `TokenVerifier` RBAC integration
- [ ] `M14-02` — OAuth 2.1 + PKCE + RFC 9728 + RFC 7591 endpoints on `macy-mcp` / `macy-web` with fail-closed security tests
- [ ] `M14-03` — "Connect Your AI" guided UI drawer + marketing prompt cheatsheet + remote MCP E2E & smoke verification
