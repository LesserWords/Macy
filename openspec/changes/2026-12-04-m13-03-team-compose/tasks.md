# Tasks — `M13-03`

- [x] **1. Archive `M13-02` & Propose `M13-03` OpenSpec**
  - Archive `2026-12-04-m13-02-magic-invites` into active `openspec/specs/`.
  - Propose `2026-12-04-m13-03-team-compose` and pass `openspec validate --all --strict --no-interactive`.

- [x] **2. Red — Write Failing Tests First (`tests/test_m13_03_team_compose.py`)**
  - Assert `infra/compose.pocket.yaml` default profile defines only `db` and `macy`, with `mcp` gated behind `profiles: ["mcp"]`.
  - Assert `infra/compose.team.yaml` defines `db`, `app`, `mcp`, `worker`, `caddy`, `backup`, publishes no DB port, sets `AUTO_MIGRATE="true"`, includes `team-collab` default capabilities, and contains no `MACY_TEST_USER_EMAIL` or hardcoded vendor keys.
  - Assert `infra/Caddyfile` routes `/.well-known/*` and `/mcp*` to `mcp:8765`, `.github/workflows/ci.yml` validates `compose.team.yaml`, and `docs/runbook.md` documents Coolify/Dokploy in ~80% ASD-STE100 format with Mermaid.

- [x] **3. Green — Minimal Implementation, Docs & Universal Quality Gate**
  - Create `infra/compose.team.yaml`, add `--profile mcp` to `infra/compose.pocket.yaml`, update `infra/Caddyfile` and `.github/workflows/ci.yml`.
  - Update `docs/runbook.md`, `README.md`, `docs/features/F20-operations.md`, `docs/adr/ADR-039-turnkey-team-deployment.md`, and `docs/plans/M13.md`.
  - Run `docker compose -f infra/compose.team.yaml config -q`, `docker compose -f infra/compose.pocket.yaml --profile mcp config -q`, and `sh scripts/check.sh`.
