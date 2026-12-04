# Proposal

**Plan Item:** `M13-03` — Turnkey Team Stack (`infra/compose.team.yaml`), Pocket Preservation & Ops Guide
**Issue:** #25
**Features:** `F20`, `F21`, `F22`
**ADRs:** `ADR-012`, `ADR-030`, `ADR-039`

## Why

Macy currently offers a 2-container zero-`.env` solo stack (`infra/compose.pocket.yaml`) and a manual SSH/env-heavy production stack (`infra/compose.prod.yaml`). Marketing teams operating without daily engineering supervision need a single turnkey Compose stack (`infra/compose.team.yaml`) that boots cleanly on Coolify or Dokploy with auto-migrations, auto-generated secrets, Caddy automatic HTTPS, remote `/mcp` + `/.well-known/*` routing, and daily PostgreSQL backups—while preserving `infra/compose.pocket.yaml` at 2 default containers for solo users.

## What Changes

- **Preserve Solo Pocket (`infra/compose.pocket.yaml`):** Keep default `docker compose -f infra/compose.pocket.yaml up -d` at exactly `2` services (`db`, `macy`), while adding an opt-in `mcp` service behind `profiles: ["mcp"]`.
- **Add Turnkey Team Compose (`infra/compose.team.yaml`):** Provide a self-contained team stack (`db`, `app`, `mcp`, `worker`, `caddy`, `backup`) with `AUTO_MIGRATE="true"`, `POCKET_MODE="true"`, `MACY_DEFAULT_CAPABILITIES="core-compliance,seo-audit,editorial-pipeline,route-monitors,team-collab"`, zero exposed DB host ports, and zero hardcoded vendor keys or test identities.
- **Caddy & CI parity (`infra/Caddyfile`, `.github/workflows/ci.yml`):** Route `/.well-known/*` alongside `/mcp*` to `mcp:8765`, and validate `infra/compose.team.yaml` and `infra/compose.pocket.yaml --profile mcp` in CI `compose-config`.
- **~80% ASD-STE100 Runbook & README:** Document the 4-Tier Modular Deployment Matrix and Coolify/Dokploy 10-minute VPS deploy in `docs/runbook.md` and `README.md`.

## Out of Scope

- OAuth 2.1 Authorization Server endpoints (`/.well-known/oauth-protected-resource`, `/oauth/*`) — scheduled in `M14`.
- Railway managed template (`railway.toml`) — scheduled in post-rollout `M17-02`.

## Capabilities

### New Capabilities
- None (extends `operations` and `capabilities`).

### Modified Capabilities
- `operations`: Add `infra/compose.team.yaml` turnkey team deployment topology, Caddy `/.well-known/*` proxy routing, CI `compose-config` coverage, and Coolify/Dokploy runbook.
- `capabilities`: Preserve Solo Pocket 2-container default in `infra/compose.pocket.yaml` with opt-in `--profile mcp`.
