# ADR-039: Four-Tier Modular Deployment Matrix (`compose.pocket.yaml` Preserved + `compose.team.yaml`)

**Status:** Accepted · **Date:** 2026-12-03 · **Deciders:** Product owner
**Related:** features `F20`, `F21`, `F22`, `ADR-012`, `ADR-029`, `ADR-030`, `ADR-036`, `ADR-038` · `docs/runbook.md`

> **Reference:** [ADR-012](ADR-012-docker-compose-and-hosting.md) · [ADR-030](ADR-030-pocket-single-container-and-local-auth.md) · [Operations Runbook](../runbook.md) · [M13 Plan](../plans/M13.md) · [M17 Plan](../plans/M17.md)

## Context
Macy users span four distinct operational profiles:
- Developers/agents wanting a zero-Docker CLI or `stdio` MCP (`macy[core] --stateless`).
- Solo creators wanting a zero-`.env` local stack (`infra/compose.pocket.yaml`).
- Non-technical marketing teams needing one shared HTTPS bookmark, remote OAuth MCP, and automatic backups without SSH maintenance.
- Operators running custom staging/production split stacks (`infra/compose.prod.yaml`).

Adding team HTTPS, remote MCP, and backup containers directly into `compose.pocket.yaml` would bloat solo users. Conversely, forcing a small marketing team through raw `compose.prod.yaml` manual secret ceremony increases operational friction.

## Options considered
| Option | Complexity | Pocket Impact | Fit |
|---|---|---|---|
| **A. Keep `compose.pocket.yaml` lean (Tier 1) and add a dedicated `infra/compose.team.yaml` (Tier 2: Coolify/Dokploy VPS primary + optional `railway.toml` in `M17`)** (chosen) | Low | Zero extra containers in Pocket; optional `--profile mcp` only if requested | Every user deploys only the exact tier they need |
| B. Merge Caddy, `mcp`, `worker`, and `backup` into `compose.pocket.yaml` | Low | Bloats solo local installs from 2 to 6 containers | Violates `ADR-030` Pocket simplicity |
| C. Ship a local Desktop App (Electron/Tauri) for teams | High | Splits DB per laptop | Breaks shared approvals and remote team MCP |

## Decision
Select **Option A** and standardize Macy's **4-Tier Modular Deployment Matrix**:

```mermaid
flowchart TD
    Pick{"Who Uses Macy?"}
    Pick -- "Agent / CLI Only" --> T0["Tier 0: Stateless\nuvx macy[core] --stateless\n0 Containers"]
    Pick -- "Solo Local Creator" --> T1["Tier 1: Pocket\ninfra/compose.pocket.yaml\ndb + macy (Embedded Worker)"]
    Pick -- "Marketing Team\n(No Tech Supervision)" --> T2["Tier 2: Turnkey Team\ninfra/compose.team.yaml (Coolify/Dokploy)\nor railway.toml (Managed PaaS)"]
    Pick -- "Custom Enterprise Ops" --> T3["Tier 3: Split Prod\ncompose.yaml + compose.prod.yaml"]
```

| Tier | Entrypoint | Containers | Enabled Capabilities Default | Target RAM |
|---|---|---|---|---|
| **Tier 0 — Stateless** | `macy[core] --stateless` | `0` | `core-compliance`, `seo-audit` | `< 150 MB` |
| **Tier 1 — Solo Pocket** | `infra/compose.pocket.yaml` | `2` (`db`, `macy`; optional `--profile local-llm`, `--profile mcp`) | Solo presets (`team-collab` & `remote-mcp` off) | `~1–2 GB` |
| **Tier 2 — Turnkey Team** | `infra/compose.team.yaml` or `railway.toml` | `7` (`db`, `app`, `studio`, `mcp`, `worker`, `backup`, `caddy`; `app` runs migrations at boot) | Full + `team-collab` + `remote-mcp` (on by default, `MACY_DEFAULT_CAPABILITIES`) | `2–4 GB` |
| **Tier 3 — Custom Prod** | `compose.yaml` + `compose.prod.yaml` | `6` (`db`, `app`, `studio`, `worker`, `backup`, `caddy`) + one-shot `migrate` + optional `mcp` (`--profile mcp`; explicit `.env` + external secrets) | Operator-defined | `4 GB+` |

### Checked claims (`H2-05`)

`scripts/check_traceability.py` compares this block with Compose and the engine in `check.sh` and CI. `containers` lists services without a Compose profile.

```macy-claims
containers:
  pocket: [db, macy]
  team: [app, backup, caddy, db, mcp, studio, worker]
remote_mcp_default:
  pocket: false
  team: true
```

## Consequences
- Easier: Solo Pocket stays fast and zero-config; marketing teams get a 10-minute Coolify/Dokploy (or Railway) deploy with HTTPS, OAuth MCP, and daily backups.
- Harder: CI `compose-config` validates one additional Compose file (`infra/compose.team.yaml`).

## Revisit when
Team workloads exceed a single 4 GB host and require horizontal worker autoscaling.

## Action items
- [x] `M13-03` — Add `infra/compose.team.yaml`, preserve `compose.pocket.yaml` 2-container default (with optional `--profile mcp`), validate in CI, and document Coolify/Dokploy in `docs/runbook.md`
- [ ] `M17-02` — Add `railway.toml` and verify managed `staging`/`production` deployment readiness
