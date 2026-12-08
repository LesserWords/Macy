# ADR-045: Railway Managed Deployment Keeps One Caddy Origin

**Status:** Accepted · **Date:** 2026-12-07 · **Deciders:** Product owner (chose option (a) for `M17-02`)
**Amends:** [ADR-041](ADR-041-studio-serving-topology.md) (serving topology on Railway)
**Related:** features F20, F21, ADR-012, ADR-038, ADR-039, ADR-040, ADR-041, [M17-02](../plans/M17.md#m17-02)

> **Reference:** [`railway.toml`](../../railway.toml) · [`infra/railway/`](../../infra/railway/) · [Runbook → Option C](../runbook.md#option-c--railway-managed-paas) · [M17 plan](../plans/M17.md)

## Context
ADR-041 serves Studio, the OAuth authorization server, and `/mcp` from one HTTPS origin. Caddy routes by path. `M17-02` adds Railway as an optional managed path next to the VPS and Pocket Compose files. Railway gives each service its own domain and terminates TLS at its edge. It runs no Caddy by default. OAuth clients read the issuer and the protected-resource metadata (RFC 9728) from that one origin (ADR-040).

## Options considered
| Option | Complexity | Cost | Fit |
|---|---|---|---|
| **A. One public Caddy service on Railway that keeps the ADR-041 path routes; Studio, MCP, and worker stay private** (chosen) | Low | One small extra service | Same origin, issuer, and smoke checks as the VPS stack |
| B. Separate public Studio and MCP domains; `MCP_PUBLIC_URL` and RFC 9728 metadata name the Studio origin as the authorization server | Medium | No Caddy | Cross-origin OAuth, new tests, and new failure modes |

## Decision
1. On Railway, one public `caddy` service is the only public service. It builds from `infra/railway/Caddy.Dockerfile`, and `infra/railway/Caddyfile` keeps the ADR-041 routes. It listens on `$PORT` with `auto_https off`, because Railway terminates TLS. It still sets HSTS.
2. `studio`, `mcp`, and `worker` build from `infra/Dockerfile` and reach each other on Railway's private network (`<service>.railway.internal`). `railway.toml` configures `studio`, and `infra/railway/*.toml` configure the other services.
3. `studio` runs `python -m engine.migrations` as Railway's pre-deploy command, with the owner database URL. The same step sets the `app` and `retention` role passwords from `APP_DB_PASSWORD` and `RETENTION_DB_PASSWORD`, the step `scripts/deploy.sh` does on a VPS.
4. Backups use the same `scripts/backup.sh`. When `BACKUP_S3_URI` is set, it uploads each dump to an S3-compatible bucket (Railway Buckets or any S3 API) and fails closed when the upload fails.
5. Railway is optional. It adds no Python dependency, and it does not change `macy[core]` or `infra/compose.pocket.yaml`.

```mermaid
flowchart LR
    Edge["Railway edge (TLS)"] --> Caddy["caddy (public, $PORT)"]
    Caddy -->|"/mcp*, /.well-known/oauth-protected-resource*"| MCP["mcp.railway.internal:8765"]
    Caddy -->|"everything else"| Studio["studio.railway.internal:8000"]
    Studio --> PG[("Railway PostgreSQL 18")]
    MCP --> PG
    Worker["worker (private)"] --> PG
    Backup["backup (private)"] --> PG
    Backup -->|"aws s3 cp"| Bucket[("S3-compatible bucket")]
```

## Consequences
- Easier: The OAuth issuer, routes, and `post_deploy_smoke.py --check-mcp --check-oauth` stay the same on the VPS and on Railway.
- Harder: One more Railway service. Caddy must trust the Railway edge's `X-Forwarded-*` headers, so the Studio sees `https`.
- Harder: Railway does not run the Compose `migrate` service or `deploy.sh`, so the migration step also sets the role passwords.

## Revisit when
- Railway offers path-based routing at its edge, or
- MCP needs to scale apart from Studio on its own domain.

## Action items
- [x] M17-02 — Add `railway.toml`, `infra/railway/`, S3 upload in `backup.sh`, role passwords in `engine.migrations`, and `--check-oauth`.
- [ ] Owner — Create the Railway `staging` and `production` environments and run the smoke checks (runbook, Option C).
