# operations Delta Specification

## ADDED Requirements

### Requirement: Team stack serves the ADR-041 topology
The Team and production stacks SHALL run a `studio` uvicorn service, Caddy SHALL route `/api/*`, `/oauth/*`, `/studio/*`, and authorization-server metadata to `studio:8000` and `/mcp*` plus protected-resource metadata to `mcp:8765`, and the Team stack SHALL enable `remote-mcp` by default (`ADR-039`, `ADR-041`, `F20`).

#### Scenario: Caddy routes
- **WHEN** the Caddyfile is read
- **THEN** each ADR-041 path maps to its service and the catch-all maps to `app:8501`
- **Tests:** `tests/test_h1_04_remote_mcp_boot.py::test_caddy_routes_follow_adr_041`

#### Scenario: Deployed smoke
- **WHEN** CI boots the Team stack
- **THEN** `scripts/stack_smoke.py team` passes
- **Tests:** `tests/test_h2_02_stack_smoke.py::test_team_probes_pass_on_adr_041_topology`

### Requirement: Containers are ready to serve after boot
The worker service SHALL run the polling loop (`--worker`), the Team `app` and Pocket `macy` services SHALL apply migrations before Streamlit starts, and Pocket `mcp` SHALL start after `macy` is healthy (`ADR-030`, `F20`).

#### Scenario: Worker loop
- **WHEN** the stack starts
- **THEN** the worker runs `python -m engine --worker`
- **Tests:** `tests/test_h1_04_remote_mcp_boot.py::test_stacks_run_studio_and_a_polling_worker`

#### Scenario: Pocket MCP after migrations
- **WHEN** Pocket starts with `--profile mcp`
- **THEN** `mcp` connects as role `app` after `macy` applied migrations, and `scripts/stack_smoke.py pocket` passes
- **Tests:** `tests/test_h1_04_remote_mcp_boot.py::test_pocket_mcp_waits_for_migrated_database`, `tests/test_h2_02_stack_smoke.py::test_pocket_probes_require_health_and_challenge`
