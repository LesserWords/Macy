# operations Delta Specification

## MODIFIED Requirements

### Requirement: Declarative Compose environments
The repository SHALL provide `compose.yaml`, `compose.override.yaml`, `compose.e2e.yaml`, and `compose.prod.yaml` covering local development, offline E2E, and production deployment topologies.

#### Scenario: Local development stack starts healthy
- **WHEN** `docker compose up -d` executes
- **THEN** the `db`, `migrate`, `studio`, and `worker` services initialize without errors, with healthchecks passing and no host-installed Python or Postgres required
- **Tests:** `tests/test_compose_and_docker.py::test_compose_files_exist_and_define_services`

#### Scenario: Compose configurations validate cleanly in CI
- **WHEN** `docker compose config` runs across all Compose file combinations (`compose.yaml`, with override, with e2e, and with prod)
- **THEN** all configurations parse without errors
- **Tests:** `tests/test_compose_and_docker.py::test_squawk_and_compose_config_configured`

### Requirement: Staging deploys automatically with one-shot migrations
The repository SHALL provide a deploy workflow and deploy script that, on merge to `main`, build and publish the image, run database migrations exactly once before replacing running services, health-check the result, and restore the previous version when the post-deploy check fails.

#### Scenario: Failing migration leaves the previous version running
- **WHEN** a deploy runs with a migration that fails
- **THEN** the deploy exits non-zero and the previously running `studio` and `worker` containers are not recreated
- **Tests:** `tests/test_deploy_script.py::test_deploy_and_rollback_manage_mcp_without_rerunning_migrations`

#### Scenario: Unhealthy release is rolled back
- **WHEN** the post-deploy smoke test fails
- **THEN** the previous image tag is redeployed and the deploy exits non-zero
- **Tests:** `tests/test_deploy_script.py::test_deploy_and_rollback_manage_mcp_without_rerunning_migrations`

#### Scenario: Placeholder secrets are rejected
- **WHEN** the deploy preflight finds a missing, world-readable or placeholder-valued environment file
- **THEN** it exits non-zero before any container is touched
- **Tests:** `tests/test_deploy_script.py::test_deploy_preflight_rejects_placeholders`

### Requirement: Application container serves the admin UI
The runtime image SHALL contain the Studio API and SPA, industry packs, and prompts, and the `studio` service (Pocket: `macy`) SHALL run `uvicorn engine.api.app:create_api_app --factory` with a `/healthz` healthcheck.

#### Scenario: App service reports healthy
- **WHEN** the `studio` service starts
- **THEN** `/healthz` responds `{"status":"ok"}` and the container reports healthy
- **Tests:** `tests/test_m16_03_studio_cutover.py::test_image_runs_studio`, `tests/test_m16_03_studio_cutover.py::test_pocket_serves_studio_with_embedded_worker`

### Requirement: Production Compose baseline and isolated environment configuration
The repository SHALL provide `.env.prod.example` so the production stack (`macy-prod`) runs with the exact same `compose.yaml` + `compose.prod.yaml` topology locally and on a VPS, with its own `.env`, database, subdomain, and Google redirect URI (`/api/v1/auth/google/callback`), without exposing the database port (`F20 AC1, AC4`, `ADR-012`).

#### Scenario: Production Compose configuration renders cleanly and exposes only Caddy
- **WHEN** `docker compose --env-file .env.prod.example -f compose.yaml -f compose.prod.yaml config` is executed
- **THEN** it renders cleanly with `APP_ENV=production`, `COMPOSE_PROJECT_NAME=macy-prod`, no published database port (`5432`), and healthchecks on every long-running service
- **Tests:** `tests/test_compose_and_docker.py::test_compose_prod_healthchecks_and_no_test_identities`

### Requirement: Production deploys on release tags with J1 read-only smoke test and rollback
The repository SHALL configure `.github/workflows/deploy.yml` so pushing a `v*` tag builds the release image, deploys `/opt/macy/prod` (`environment: production`), executes `scripts/post_deploy_smoke.py` (`/healthz` plus read-only J1 Playwright verification in Studio) against `PROD_APP_URL`, marks the deploy as failed if any check fails, and rolls back to the previous deployed tag (`F20 AC3`, `ADR-012`, `ADR-019`).

#### Scenario: Release tag deploy executes smoke test and rolls back on failure
- **WHEN** a `v*` tag triggers `deploy-prod` and the post-deploy `J1 read-only + health` smoke test fails
- **THEN** the workflow restores the previous image tag via `scripts/deploy.sh` and reports the job as failed
- **Tests:** `tests/test_compose_and_docker.py::test_deploy_workflow_structure`

#### Scenario: Post-deploy smoke verifier rejects failing health or UI errors and performs read-only J1 checks
- **WHEN** `scripts/post_deploy_smoke.py` runs against a target URL
- **THEN** it fails non-zero when `/healthz` does not return `{"status":"ok"}` or Studio shows an error alert, and opens **Workspace Settings → Campaign** read-only without saving
- **Tests:** `tests/test_post_deploy_smoke.py::test_check_health_succeeds_and_fails`, `tests/test_post_deploy_smoke.py::test_run_post_deploy_smoke_j1_readonly_and_auth_enforcement`

### Requirement: Opt-in containerized MCP service behind Caddy with zero raw port exposure in production
The repository SHALL define an opt-in `mcp` Compose service (`profiles: ["mcp"]`) across `compose.yaml`, `compose.override.yaml`, `compose.e2e.yaml`, and `compose.prod.yaml`, routing `/mcp*` via `Caddyfile` while exposing zero raw MCP host ports (`8765`) in `compose.prod.yaml`, isolating `MCP_AUTH_TOKEN` outside `x-app-env`, omitting `MACY_TEST_USER_EMAIL`, and providing a `/healthz` healthcheck (`F20`, `F21 AC9`, `ADR-012`, `ADR-027`).

#### Scenario: Compose matrix validates with and without MCP profile while keeping prod hardened
- **WHEN** `docker compose ... config` renders `compose.yaml`, `compose.override.yaml`, `compose.e2e.yaml`, and `compose.prod.yaml` (both default and `--profile mcp`)
- **THEN** all configurations validate cleanly, `compose.prod.yaml` exposes zero `5432`, `8000`, or `8765` host ports, keeps `MCP_AUTH_TOKEN` and `GOOGLE_CLIENT_SECRET` out of `x-app-env`, omits `MACY_TEST_USER_EMAIL`, and defines a healthcheck on `mcp`
- **Tests:** `tests/test_compose_and_docker.py::test_compose_prod_mcp_isolation_and_healthcheck`

### Requirement: Deploy script preflight, rollback, and smoke check coverage for MCP
`scripts/deploy.sh`, `scripts/post_deploy_smoke.py`, CI/deploy/live-E2E workflows, and `docs/runbook.md` SHALL support MCP preflight secret validation, targeted rollback of `mcp`, post-deploy `/mcp` `401`/authenticated smoke verification (`--check-mcp`), and operator key management procedures (`F20 AC2, AC3`, `F21 AC9, AC10`, `ADR-019`, `ADR-027`).

#### Scenario: Deploy preflight blocks placeholder MCP_AUTH_TOKEN when MCP is enabled
- **WHEN** `scripts/deploy.sh --preflight-only` executes with `MCP_ENABLED=true` and `MCP_AUTH_TOKEN` unset or equal to a `CHANGE_ME` placeholder
- **THEN** preflight exits non-zero before touching containers
- **Tests:** `tests/test_deploy_script.py::test_deploy_preflight_rejects_mcp_placeholder`

#### Scenario: Post-deploy smoke verifies fail-closed 401 on unauthenticated MCP endpoint
- **WHEN** `scripts/post_deploy_smoke.py --check-mcp` runs against a target URL
- **THEN** it verifies unauthenticated `POST <url>/mcp` returns HTTP `401`, and verifies authenticated MCP `initialize` + `macy_list_workspaces` when a token is provided
- **Tests:** `tests/test_post_deploy_smoke.py::test_post_deploy_smoke_mcp_auth_and_401`

#### Scenario: Local macy-prod rehearsal and rollback cover MCP service cleanly
- **WHEN** `scripts/deploy.sh` and `scripts/deploy.sh --rollback <prev_tag>` run locally against `macy-prod` with `COMPOSE_PROFILES=mcp`
- **THEN** `mcp` starts healthy behind Caddy, passes `post_deploy_smoke.py --check-mcp --insecure`, and rolls back cleanly alongside `studio` and `worker` on smoke failure without touching migrations
- **Tests:** `tests/test_deploy_script.py::test_deploy_and_rollback_manage_mcp_without_rerunning_migrations`

### Requirement: Zero-config Pocket single-container runtime (Path A)
The repository SHALL provide `compose.pocket.yaml` and runtime bootstrap modules (`engine/bootstrap.py`, `engine/migrations.py`, and embedded worker supervision in `engine/__main__.py`) so that setting `POCKET_MODE=true`, `AUTO_MIGRATE=true`, and `EMBEDDED_WORKER=true` starts Macy with zero pre-configured `.env` secrets, zero separate `migrate` or `worker` containers, and persistent `/data` key storage while leaving `compose.prod.yaml` fail-fast guarantees unchanged (`ADR-030`, `F22 AC4, AC6`).

#### Scenario: Pocket mode generates persistent secrets and applies SQL migrations on startup
- **WHEN** the Pocket runtime boots with `POCKET_MODE=true`, `AUTO_MIGRATE=true`, and an empty `${MACY_DATA_DIR}` directory
- **THEN** `ensure_pocket_secrets()` atomically writes a valid `APP_ENCRYPTION_KEY` into `${MACY_DATA_DIR}/.macy_secrets.json` (`0600`), reuses that key on subsequent boots, and `apply_pending_migrations()` executes pending `-- migrate:up` SQL migrations idempotently into `schema_migrations`
- **Tests:** `tests/test_pocket_bootstrap.py::test_ensure_pocket_secrets_generates_persists_and_reuses_keys`, `tests/test_pocket_bootstrap.py::test_python_migration_runner_applies_idempotently`

#### Scenario: Embedded worker runs under a PostgreSQL advisory lock
- **WHEN** `EMBEDDED_WORKER=true` is enabled in the API process
- **THEN** `start_embedded_worker()` spawns at most one daemon thread guarded by `pg_try_advisory_lock` to run `run_worker_tick()` without blocking API startup
- **Tests:** `tests/test_embedded_worker.py::test_start_embedded_worker_idempotent_and_advisory_locked`

#### Scenario: Pocket Compose renders with zero .env file
- **WHEN** `docker compose -f compose.pocket.yaml config -q` executes in a clean environment without `.env`
- **THEN** the configuration validates cleanly with `db` and `macy` healthchecks and persistent `macy_data:/data` volume
- **Tests:** `tests/test_compose_and_docker.py::test_compose_pocket_zero_env_stack`
