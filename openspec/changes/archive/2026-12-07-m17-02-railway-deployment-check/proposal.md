# Proposal

**Plan Item:** `M17-02` — Optional Railway PaaS template and staging/production check
**Issue:** #100 (part of #29)
**Features:** `F20`, `F21`
**ADRs:** `ADR-045` (amends `ADR-041`), `ADR-012`, `ADR-038`, `ADR-039`, `ADR-040`

## Why

Some teams want a managed host instead of a VPS. Railway gives each service its own domain and runs no Caddy, while ADR-041 serves Studio, OAuth, and `/mcp` from one origin. The owner chose to keep that one origin with a public Caddy service on Railway (ADR-045).

## What Changes

- `railway.toml` configures the `studio` service: `infra/Dockerfile`, a `/healthz` health check, and `python -m engine.migrations` as the pre-deploy step.
- `infra/railway/` holds the `caddy`, `mcp`, `worker`, and `backup` service files. The Railway Caddyfile listens on `$PORT`, turns off automatic HTTPS, keeps the ADR-041 routes, and sets HSTS.
- `python -m engine.migrations` sets the `app` and `retention` role passwords from `APP_DB_PASSWORD` and `RETENTION_DB_PASSWORD` when they are set.
- `scripts/backup.sh` uploads each dump to an S3-compatible bucket when `BACKUP_S3_URI` is set, and fails closed when the upload fails.
- `scripts/post_deploy_smoke.py --check-oauth` checks `/healthz`, `/.well-known/oauth-protected-resource`, the unauthenticated `/mcp` `401` with `WWW-Authenticate`, and HSTS.
- The runbook adds **Option C — Railway Managed PaaS**.

## Out of Scope

- Creating the Railway projects and environments: this needs the owner's Railway account (owner task).
- Separate Studio and MCP domains (ADR-045 option B).
- Any Python dependency, any change to `macy[core]`, and any change to `infra/compose.pocket.yaml`.
- `M17-03` hallway test.

## Capabilities

### New Capabilities
- None.

### Modified Capabilities
- `operations`: optional Railway deployment, S3 backup upload, migration-time role passwords, and the OAuth post-deploy smoke check.
