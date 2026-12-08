# ADR-041: Studio Serving Topology Until Streamlit Removal (`M16-03`)

**Status:** Accepted (2026-12-05) · **Date:** 2026-12-05 · **Deciders:** Product owner
**Amended by:** [ADR-045](ADR-045-railway-single-caddy-origin.md) (Railway keeps one origin with a public Caddy service)
**Related:** features `F19`, `F20`, `F21`, `F22`, `ADR-012`, `ADR-030`, `ADR-036`, `ADR-038`, `ADR-039`, `ADR-040` · Issue #38

> **Reference:** [ADR-036](ADR-036-marketing-studio-react-fastapi.md) · [ADR-039](ADR-039-turnkey-team-deployment.md) · [ADR-040](ADR-040-unified-identity-and-oauth-authorization-server.md) · [H1 Plan](../plans/H1.md#h1-03)

## Context
`M15-01`/`M15-02` built the FastAPI Studio API and the React SPA, but no Compose file runs them:

- `infra/Caddyfile` sends `/mcp*` and `/.well-known/*` to `mcp:8765` and everything else, including `/oauth/*`, to Streamlit `app:8501`. OAuth register, authorize, token, and consent requests therefore reach Streamlit and fail.
- `engine/api/app.py` mounts the SPA at `/`, which collides with Streamlit at `/`.
- Solo Pocket runs one `macy` container with Streamlit; `--profile mcp` adds an `mcp` container on `localhost:8765`.

Streamlit stays until `M16-03`, so both UIs must run side by side for `M15-03` → `M16-02`.

## Options considered
| Option | Complexity | Fit |
|---|---|---|
| **A. Separate `studio` service (same image, `uvicorn engine.api.app:create_app`) in Team and production stacks; Caddy routes by path; SPA under `/studio/` until `M16-03`** (recommended) | Low | One process per container; Streamlit untouched; clean cutover by flipping one Caddy route |
| B. Run Streamlit and uvicorn in one `app` container (supervisor) | Medium | Two processes per container; harder health checks and logs |
| C. Studio on a separate subdomain (`studio.<domain>`) | Medium | Extra DNS and certificate per install; cookies and OAuth issuer split across hosts |

## Decision
Select **Option A**.

```mermaid
flowchart LR
    Caddy{"Caddy"}
    Caddy -->|"/mcp*, /.well-known/oauth-protected-resource*"| MCP["mcp:8765"]
    Caddy -->|"/api/*, /oauth/*, /.well-known/oauth-authorization-server*, /studio/*"| Studio["studio:8000 (uvicorn)"]
    Caddy -->|"everything else (until M16-03)"| App["app:8501 (Streamlit)"]
```

1. **Team and production stacks:** Add a `studio` service from the existing image, bound only to the internal network, with a `/healthz` check.
2. **Caddy routes:** As in the diagram. `/.well-known/oauth-authorization-server*` goes to `studio` (`ADR-040`); `/.well-known/oauth-protected-resource*` stays on `mcp`.
3. **SPA path:** Build the SPA with base `/studio/` and mount it there until `M16-03`. At `M16-03`, mount it at `/`, route the catch-all to `studio`, and delete the `app` service.
4. **Solo Pocket:** Keep the single Streamlit container until `M16-03`, then switch its command to uvicorn. Pocket `--profile mcp` serves `localhost` clients with personal access tokens; OAuth connectors need a public HTTPS URL, which Pocket does not provide.
5. **Issuer URL:** Derive the OAuth issuer from the public HTTPS origin (`MCP_PUBLIC_URL`, default `https://$DOMAIN`). Fail startup with a clear message when `remote-mcp` OAuth is on and no HTTPS origin is set (`H1-04`).

## Consequences
- Easier: Studio pages can ship behind the live Streamlit UI; cutover at `M16-03` is one route change plus one service deletion.
- Harder: One more container (~60 MB RAM) in Team/production until `M16-03`; SPA asset paths must respect `/studio/`.

## Revisit when
Macy serves the Studio from a CDN or needs separate scaling for API and SPA.

## Action items
- [x] `H1-04` — Add `studio` service and Caddy routes; issuer from the public HTTPS origin; Team stack boot smoke in CI
- [x] `M15-03` — Build SPA with base `/studio/`
- [x] `M16-03` — Mount SPA at `/`, remove `app` service and Streamlit (#79, #80; `/studio/*` redirects to `/`)
