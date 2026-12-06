# operations Delta Specification

## ADDED Requirements

### Requirement: Turnkey team Compose stack with Coolify/Dokploy support and Pocket preservation
The repository SHALL provide `infra/compose.team.yaml` for turnkey HTTPS team deployments (Caddy TLS, `app`, `mcp`, `worker`, internal `db`, `backup`, `AUTO_MIGRATE=true`, `team-collab` enabled) while preserving `infra/compose.pocket.yaml` at `2` default services (`db`, `macy`) with `mcp` opt-in behind `--profile mcp` (`ADR-030`, `ADR-039`, `F20`).

#### Scenario: Pocket preserves 2-container default and Team stack enforces HTTPS & private DB
- **WHEN** `infra/compose.pocket.yaml` and `infra/compose.team.yaml` are parsed and validated with `docker compose config -q`
- **THEN** `compose.pocket.yaml` keeps only `db` and `macy` active by default (`mcp` under `profiles: ["mcp"]`), and `compose.team.yaml` exposes only Caddy `80`/`443` while proxying `/mcp*` and `/.well-known/*` to `mcp:8765`
