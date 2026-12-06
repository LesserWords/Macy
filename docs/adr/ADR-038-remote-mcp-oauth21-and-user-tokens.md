# ADR-038: Modular `remote-mcp` Capability — OAuth 2.1 (RFC 9728) & Per-User Tokens

**Status:** Accepted · **Date:** 2026-12-04 · **Deciders:** Product owner
**Amended by:** [ADR-040](ADR-040-unified-identity-and-oauth-authorization-server.md) (authorization server moves to the Studio API) · [ADR-041](ADR-041-studio-serving-topology.md) (Caddy routes; Pocket `--profile mcp` uses personal access tokens only)
**Related:** features `F01`, `F19`, `F21`, `F22`, `ADR-013`, `ADR-027`, `ADR-029`, `ADR-037` · `docs/MCP.md`

> **Reference:** [ADR-027](ADR-027-mcp-server.md) · [ADR-029](ADR-029-capability-plugins-and-switchboard.md) · [ADR-037](ADR-037-team-rbac-and-magic-invites.md) · [MCP Guide](../MCP.md) · [M14 Plan](../plans/M14.md)

## Context
[ADR-027](ADR-027-mcp-server.md) shipped `macy mcp` over `stdio` and HTTPS `streamable-http`. Today, `streamable-http` relies on one static `MCP_AUTH_TOKEN` and one `MCP_ACTOR_EMAIL` in `.env`.

Non-technical marketers cannot edit JSON config files, and **Claude.ai / Claude Desktop Custom Connectors** require **OAuth 2.1 + PKCE + Protected Resource Metadata (RFC 9728)**. Conversely, developers running `macy[core]` `--stateless` over `stdio` or solo Pocket users who do not expose `/mcp` publicly must not carry extra OAuth server overhead or mandatory setup steps.

## Options considered
| Option | Complexity | Stateless / Pocket Impact | Fit |
|---|---|---|---|
| **A. Opt-in `remote-mcp` capability adding OAuth 2.1 (`mcp.server.auth`, RFC 9728 + PKCE + DCR) + per-user `user_mcp_tokens` strictly on `streamable-http`** (chosen) | Medium | Zero impact on `stdio` / `--stateless`; opt-in (`--profile mcp`) on Pocket | Zero-JSON browser login for marketers; zero bloat for local `stdio` & Pocket users |
| B. Keep single static `MCP_AUTH_TOKEN` | Very Low | None | Fails Claude Custom Connectors; no per-user RBAC or individual revocation |
| C. Require external OAuth IdP (Auth0 / Okta) for all MCP users | High | Breaks self-contained deploys | Adds external cost and setup complexity |

## Decision
Select **Option A**.

```mermaid
sequenceDiagram
    participant User as Marketer (Claude / ChatGPT)
    participant MCP as macy-mcp (/mcp)
    participant Auth as Macy OAuth 2.1 (/oauth/*)
    participant Svc as engine.services (RBAC)

    User->>MCP: POST /mcp (No Token)
    MCP-->>User: 401 + WWW-Authenticate (RFC 9728 Metadata URL)
    User->>Auth: Dynamic Register + /oauth/authorize (PKCE S256)
    Auth-->>User: Browser Sign-In (Google or Local Password) -> Code
    User->>Auth: POST /oauth/token (Code + Verifier)
    Auth-->>User: Scoped Per-User Access Token
    User->>MCP: POST /mcp (Bearer Token)
    MCP->>Svc: Execute Tool as Verified user_id + Role
```

1. **Preserve Lightweight `stdio` & `--stateless` Modes:** `macy mcp --transport stdio [--stateless]` bypasses HTTP OAuth endpoints completely and requires zero new dependencies in `macy[core]`.
2. **Modular Activation (`remote-mcp` Capability & `--profile mcp`):**
   - Enable `remote-mcp` by default in `compose.team.yaml`.
   - Keep `remote-mcp` opt-in in `compose.pocket.yaml` (`docker compose -f infra/compose.pocket.yaml --profile mcp up -d`) so solo Pocket runs a single app container by default.
3. **OAuth 2.1 + Per-User PATs (`user_mcp_tokens`):**
   - Implement RFC 9728 (`/.well-known/oauth-protected-resource`), RFC 8414, RFC 7591 (`/oauth/register`), and PKCE S256 (`/oauth/authorize`, `/oauth/token`) using `mcp.server.auth`.
   - Support SHA-256-hashed per-user Personal Access Tokens (`macy_pat_...`) for Cursor, Antigravity, and Claude Code.
   - Enforce `ADR-037` RBAC (`admin` / `editor` / `viewer`) per user on every tool call; revoking a token or removing a member returns `401` immediately.
4. **Guided "Connect Your AI" UI Wizard:** Provide 1-click URL copy for OAuth connectors, 1-click PAT config copy for IDE clients, and plain-language marketing starter prompts.

### Checked claims (`H2-05`)

`scripts/check_traceability.py` compares this block with Compose and the engine in `check.sh` and CI.

```macy-claims
remote_mcp_default:
  pocket: false
  team: true
```

## Consequences
- Easier: Marketers connect Claude or ChatGPT in 60 seconds via browser login; `stdio` and Pocket users incur zero extra setup or RAM overhead.
- Harder: Requires strict security tests for PKCE S256, redirect URI allowlists, and token revocation.

## Revisit when
Macy delegates all web and MCP token issuance to an external enterprise OIDC Authorization Server.

## Action items
- [x] `M14-01` — Add `user_mcp_tokens`, RBAC `TokenVerifier`, `remote-mcp` capability plugin, and `stdio`/`--stateless` non-bloat tests
- [x] `M14-02` — Implement OAuth 2.1 + PKCE + RFC 9728 + RFC 7591 endpoints for `streamable-http`
- [x] `M14-03` — Add "Connect Your AI" wizard, starter prompts, and optional `--profile mcp` in `compose.pocket.yaml`
