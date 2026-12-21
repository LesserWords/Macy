# Proposal

**Plan Item:** `H1-04` — Remote MCP Boots in Team Stack & Pocket `--profile mcp`
**Issue:** #38
**Features:** `F20`, `F21`, `F22`
**ADRs:** `ADR-038`, `ADR-039`, `ADR-040`, `ADR-041`

## Why

CI job `stack-smoke` (`H2-02`) showed that the deployed stacks do not work:

- Team `mcp` stops at startup in production because `MCP_AUTH_TOKEN` is required, although per-user tokens are the intended method.
- OAuth routes live on the MCP app at the issuer root, but Caddy sends only `/mcp*` and `/.well-known/*` to it, so `/register`, `/authorize`, and `/token` reach Streamlit. No service serves the Studio API.
- The OAuth issuer defaulted to `http://0.0.0.0:8765`.
- The `worker` service runs `python -m engine` without `--worker`, so it exits and never processes queued runs.
- Migrations ran only on the first Streamlit page view, and the image held no `db/migrations`, so they never ran. Pocket `--profile mcp` failed with `password authentication failed` because role `app` did not exist.

## What Changes

- **Issuer:** `resolve_issuer()` returns `MCP_PUBLIC_URL`, else `https://$DOMAIN`, else `None` (OAuth off, personal access tokens only). A non-loopback `http://` issuer stops startup.
- **Authorization server in Studio:** `create_api_app()` mounts RFC 8414 metadata at the root and the OAuth endpoints under `/oauth/*`. The SPA moves to `/studio/`.
- **MCP is the resource server only:** `/mcp`, `/healthz`, and RFC 9728 metadata that names the Studio issuer.
- **Static token is optional:** Production starts without `MCP_AUTH_TOKEN`. A configured static token still needs `MCP_ACTOR_EMAIL`.
- **Topology:** `studio` (uvicorn) service in `compose.yaml`, `compose.team.yaml`, and `compose.prod.yaml`; Caddy path routing per `ADR-041`; `remote-mcp` on by default in Team.
- **Boot fixes:** `worker` runs `--worker`; Team `app` and Pocket `macy` run `python -m engine.migrations` before Streamlit; Pocket `mcp` waits for a healthy `macy`; the image copies `db/migrations` and installs the `ui` extra (`fastapi`).

## Out of Scope

- Consent hardening (`H1-05`) and server-side sessions (`H1-06`).
- Making `stack-smoke` a required check (`H2-07`).

## Capabilities

### New Capabilities
- None.

### Modified Capabilities
- `mcp-server`: Issuer derivation, resource-server-only MCP app, optional static token.
- `operations`: Studio service, Caddy routing, worker loop, and migrations at boot.
