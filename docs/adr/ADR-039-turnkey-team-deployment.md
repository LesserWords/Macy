# ADR-039: Turnkey Team Deployment (`infra/compose.team.yaml` for Coolify/Dokploy VPS or Railway)

**Status:** Proposed · **Date:** 2026-12-03 · **Deciders:** Product owner
**Related:** features `F20`, `F21`, `F22`, `ADR-012`, `ADR-030`, `ADR-036`, `ADR-038` · `docs/runbook.md`

## Context
Macy currently has two deployment extremes:
- [infra/compose.pocket.yaml](../../infra/compose.pocket.yaml) (`ADR-030`): zero-`.env` local stack, but localhost-only, no HTTPS, no remote MCP endpoint, and no automated offsite backups.
- [infra/compose.prod.yaml](../../infra/compose.prod.yaml) (`ADR-012`): production-hardened VPS stack, but requires manual SSH setup, hand-crafted `.env` secrets, and manual `deploy.sh` orchestration.

For an unsupervised marketing team, Macy must be deployed **once** to a shared HTTPS URL (`https://macy.<domain>`) with automatic TLS, remote `/mcp` routing, automated PostgreSQL backups, and one-click/Git-push updates so the marketing team never touches Docker or terminals and the engineer spends near-zero time on ops.

## Options considered
| Option | Complexity | Cost | Fit |
|---|---|---|---|
| **A. Unified `infra/compose.team.yaml` supporting Coolify/Dokploy on a single 4 GB VPS (primary) + optional `railway.toml` managed template (secondary)** (chosen) | Low | ~\$10–\$20/mo (VPS) or ~\$15–\$35/mo (Railway) | Best balance of fixed cost, automatic HTTPS, Git-push deploys, S3 backups, and zero-ops optionality |
| B. Package Macy as a local Desktop App (Electron/Tauri) | High | \$0 | Splits Postgres across laptops; breaks shared approval queues and remote MCP |
| C. Raw SSH + manual `deploy.sh` only | Medium | ~\$10/mo | Higher ongoing engineering babysitting for upgrades and secret rotation |

## Decision
Option **A**.
- **Unified Team Stack (`infra/compose.team.yaml`):** Combine Pocket's automatic migrations (`AUTO_MIGRATE=true`) and auto-generated Fernet/cookie secrets (when not explicitly supplied) with Production's Caddy HTTPS ingress, internal-only Postgres, remote `macy-mcp` (`/mcp` + `/.well-known/*`), `macy-worker`, and daily `backup` service.
- **Primary Self-Hosted Path (Coolify / Dokploy):** Document a 10-minute deploy flow on a 4 GB VPS using Coolify or Dokploy with Git-push auto-deploys and S3/R2 Postgres backups.
- **Secondary Zero-Ops Path (Railway):** Provide a post-rollout Railway verification plan (`M17`) with `railway.toml` for teams preferring managed PostgreSQL, S3 Buckets, and zero VPS patching.
- **Production Safety Guardrails:** Retain fail-closed checks (`APP_ENV=production` refuses `MACY_TEST_USER_EMAIL` and `--mock`; Postgres port never published publicly).

## Consequences
- Easier: One HTTPS bookmark for the entire marketing team; single-click upgrades and automated backups.
- Harder: Must validate `infra/compose.team.yaml` alongside existing compose files in CI (`compose-config`) and maintain `docs/runbook.md` for both VPS and PaaS paths.

## Revisit when
Team volume exceeds a single 4 GB host (e.g., > 50 concurrent editors or heavy Playwright browser audits requiring dedicated worker autoscaling).

## Action items
- [ ] `M13-03` — `infra/compose.team.yaml`, Caddy routing (`/`, `/api/*`, `/mcp*`, `/.well-known/*`), CI `compose-config` + `post_deploy_smoke.py` checks, and `docs/runbook.md` Coolify/Dokploy guide
- [ ] `M17-02` — Post-rollout Railway template (`railway.toml`), managed Postgres/Bucket verification, and production readiness smoke check
