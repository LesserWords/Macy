# Design — `M13-03` 4-Tier Modular Deployment Matrix

> **Reference:** [ADR-030](../../../../docs/adr/ADR-030-pocket-single-container-and-local-auth.md) · [ADR-039](../../../../docs/adr/ADR-039-turnkey-team-deployment.md) · [M13 Plan](../../../../docs/plans/M13.md)

## Deployment Topology Comparison

```mermaid
flowchart LR
    Pocket["Tier 1: compose.pocket.yaml\nDefault: db + macy (2 containers)\nOptional: --profile mcp | --profile local-llm"]
    Team["Tier 2: compose.team.yaml\nAuto-HTTPS Caddy + app + mcp + worker + db + backup\nAUTO_MIGRATE=true, team-collab On"]
    Prod["Tier 3: compose.yaml + compose.prod.yaml\nExplicit Operator Secrets + External DB/Env"]
```
