# operations Specification

## Purpose
Provides unified container images, multi-environment Docker Compose topologies (dev, test, prod), safe database migration automation with dbmate and squawk, and operational infrastructure.

## Requirements

### Requirement: Unified container image
The repository SHALL provide a multi-stage Dockerfile that builds a single minimal container image using uv and a non-root user for both application and worker runtimes.

#### Scenario: Image builds and imports engine
- **WHEN** the Docker image is built
- **THEN** it succeeds and running `python -c "import engine"` within the container exits 0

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

### Requirement: Safe SQL migrations with squawk
The repository SHALL lint all migration files in `db/migrations/*.sql` with squawk in pre-commit, `scripts/check.sh`, and CI.

#### Scenario: Safe migration passes squawk
- **WHEN** migration files adhere to non-blocking DDL rules
- **THEN** squawk exits with status 0

#### Scenario: Dangerous DDL is blocked
- **WHEN** a migration contains unsafe DDL such as non-concurrent index creation on an existing table
- **THEN** squawk flags the violation and exits non-zero

### Requirement: Safe outbound HTTP requests (safe_http)
The system SHALL validate all outbound user-supplied URLs and refuse requests to private, loopback, link-local, and metadata ranges, enforcing HTTPS in production, a 10s timeout, a 1 MB response cap, and blocking cross-host redirects.

#### Scenario: Refuse private, loopback, and cloud metadata addresses
- **WHEN** an outbound HTTP request targets a private IP, loopback, or metadata service (`169.254.169.254`, `127.0.0.1`, `10.0.0.0/8`, `::1`)
- **THEN** the request is refused with an unsafe URL error before any connection is made

#### Scenario: Enforce HTTPS in production
- **WHEN** an outbound HTTP request is made using plain HTTP while in production environment
- **THEN** the request is refused requiring HTTPS

#### Scenario: Enforce response size cap and block cross-host redirects
- **WHEN** a remote server redirects to a different host or returns more than 1 MB of response data
- **THEN** the request is aborted

### Requirement: Sentry exception tracking with secret scrubbing
The system SHALL initialize Sentry automatically across application, pipeline worker, and CLI runtimes when `SENTRY_DSN` is configured, capture unhandled and pipeline-isolated exceptions tagged with `workspace_id` and `run_id`, scrub all sensitive dict keys and inline credential patterns (DSN passwords, Bearer tokens, API keys, webhook secrets, sensitive query params) before sending, and provide `macy test-sentry` to verify end-to-end delivery (`F20 AC5`, `ADR-023`).

#### Scenario: Scrubber strips credentials and authorization headers
- **WHEN** an exception event contains API keys, passwords, Authorization headers, DSN userinfo passwords, or inline secret strings
- **THEN** the `before_send` hook scrubs all sensitive values while preserving non-sensitive token metrics

#### Scenario: Exceptions tagged with workspace and run identifiers
- **WHEN** an exception occurs within an active pipeline execution or UI render while `SENTRY_DSN` is configured
- **THEN** the event is tagged with `workspace_id` and (when active) `run_id` and captured via `capture_exception`

#### Scenario: Forced Sentry verification CLI flushes a test exception
- **WHEN** `macy test-sentry` executes with `SENTRY_DSN` set
- **THEN** it initializes Sentry, captures and flushes a forced test exception, and exits 0 (or exits non-zero when `SENTRY_DSN` is unset)

### Requirement: Heartbeat run monitoring
The system SHALL support pinging a healthcheck heartbeat URL upon run completion (`HEARTBEAT_URL`) and `${HEARTBEAT_URL}/fail` upon failure to monitor scheduled weekly run execution (`F20 AC6`, `ADR-023`).

#### Scenario: Ping heartbeat on run completion and no-op when unset
- **WHEN** a pipeline run completes or skips when unset
- **THEN** a heartbeat ping is dispatched to the configured URL, or safely skipped if no URL is set

#### Scenario: Failed run pings failure endpoint while skipped run alerts after weekly window
- **WHEN** a pipeline run fails while `HEARTBEAT_URL` is configured
- **THEN** a GET request is sent to `${HEARTBEAT_URL}/fail` instead of resetting the weekly success window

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

### Requirement: Staging stack exposes only HTTPS and no database port
The staging Compose combination SHALL publish only the reverse proxy ports, SHALL NOT publish the database port, SHALL give every long-running service a healthcheck, SHALL pin third-party images, and SHALL NOT pass the fake test identity variable to application containers.

#### Scenario: Staging configuration is safe by construction
- **WHEN** `docker compose -f compose.yaml -f compose.prod.yaml config` is rendered
- **THEN** only `caddy` publishes ports, no service sets `MACY_TEST_USER_EMAIL`, and every long-running service defines a healthcheck

### Requirement: Application container serves the admin UI
The runtime image SHALL contain the Studio API and SPA, industry packs, and prompts, and the `studio` service (Pocket: `macy`) SHALL run `uvicorn engine.api.app:create_api_app --factory` with a `/healthz` healthcheck.

#### Scenario: App service reports healthy
- **WHEN** the `studio` service starts
- **THEN** `/healthz` responds `{"status":"ok"}` and the container reports healthy
- **Tests:** `tests/test_m16_03_studio_cutover.py::test_image_runs_studio`, `tests/test_m16_03_studio_cutover.py::test_pocket_serves_studio_with_embedded_worker`

### Requirement: Operator runbook
The repository SHALL document deploy, rollback, logs, restart and first-time VPS preparation in `docs/runbook.md`.

#### Scenario: Runbook covers operational procedures
- **WHEN** an operator opens `docs/runbook.md`
- **THEN** it contains the deploy, rollback, logs, restart and VPS preparation procedures

### Requirement: Production Compose baseline and isolated environment configuration
The repository SHALL provide `.env.prod.example` so the production stack (`macy-prod`) runs with the exact same `compose.yaml` + `compose.prod.yaml` topology locally and on a VPS, with its own `.env`, database, subdomain, and Google redirect URI (`/api/v1/auth/google/callback`), without exposing the database port (`F20 AC1, AC4`, `ADR-012`).

#### Scenario: Production Compose configuration renders cleanly and exposes only Caddy
- **WHEN** `docker compose --env-file .env.prod.example -f compose.yaml -f compose.prod.yaml config` is executed
- **THEN** it renders cleanly with `APP_ENV=production`, `COMPOSE_PROJECT_NAME=macy-prod`, no published database port (`5432`), and healthchecks on every long-running service
- **Tests:** `tests/test_compose_and_docker.py::test_compose_prod_healthchecks_and_no_test_identities`

### Requirement: Nightly offsite database backups with 14-day retention
The `backup` service SHALL run a nightly `pg_dump` of the database, copy verified dumps to offsite storage, prune backups older than 14 days, include `scripts/backup.sh` in release deployment bundles, ping `BACKUP_HEARTBEAT_URL` on success, clear `.last_backup_ok` and notify `${BACKUP_HEARTBEAT_URL}/fail` / `BACKUP_ALERT_URL` on failure, and support restoring into a scratch database with matching row counts (`F20 AC4`, `ADR-012`).

#### Scenario: Backup script creates dump, syncs offsite, and prunes files older than 14 days
- **WHEN** `scripts/backup.sh --once` runs against a database and backup directories containing dumps both newer and older than 14 days (with optional `BACKUP_HEARTBEAT_URL`)
- **THEN** a new custom-format dump is written and synced to the offsite directory, dumps older than 14 days are deleted, `.last_backup_ok` is updated, `BACKUP_HEARTBEAT_URL` is pinged if set, and recent dumps are kept

#### Scenario: Failed backup clears health marker and fires failure alerts
- **WHEN** `pg_dump` or verification fails during `scripts/backup.sh`
- **THEN** `${BACKUP_DIR}/.last_backup_ok` is removed, `${BACKUP_HEARTBEAT_URL}/fail` is pinged if set, and a JSON error payload is POSTed to `BACKUP_ALERT_URL` if set

#### Scenario: Dump restores cleanly into a scratch database with matching row counts
- **WHEN** a backup dump produced by `scripts/backup.sh` is restored into a scratch PostgreSQL database via `pg_restore`
- **THEN** the restore exits 0 and table row counts in the restored database match the source database

### Requirement: Nightly data retention purge under the retention role
The system SHALL provide `macy purge` (`services.purge_expired_data`) that executes exclusively under the `retention` database role and purges expired data according to `ADR-024`: `llm_payloads` after 90 days, `documents.extracted_text` set to `NULL` (with `text_purged_at` stamped and metadata retained) after 365 days, `delivered` or `dead` `webhook_deliveries` after 30 days, and `events` after 24 months (`F20 AC7`).

#### Scenario: Purge deletes and nulls expired data per ADR-024 while keeping fresh data and facts
- **WHEN** `macy purge` runs as the `retention` role against seeded data with frozen timestamps spanning fresh and expired windows
- **THEN** `llm_payloads` older than 90 days are deleted while `usage_ledger` rows remain, `documents.extracted_text` older than 365 days is set to `NULL` with `text_purged_at` populated and `title`/`url`/`published_at`/`content_hash` preserved, `delivered` and `dead` `webhook_deliveries` older than 30 days are deleted while `pending`/`retrying` stay, and `events` older than 24 months are deleted

#### Scenario: Purge refuses execution when not connected as the retention role
- **WHEN** `services.purge_expired_data` or `macy purge` is invoked using the `app` role connection
- **THEN** it raises a permission error and modifies 0 rows

### Requirement: LGPD user anonymisation command
The system SHALL provide `macy anonymise-user <email>` (`services.anonymise_user`) that anonymises the user's `email` and `name`, removes workspace memberships, and scrubs PII fields from `events.payload` while preserving `actor_user_id` as an opaque UUID (`F20 AC8`, `ADR-024`).

#### Scenario: Anonymising a user scrubs email and name while preserving opaque event actor IDs
- **WHEN** `macy anonymise-user <email>` runs for an existing user
- **THEN** the user's `email` is replaced with an opaque `deleted-<id>@anonymised.invalid` address, `name` is set to `NULL`, their `memberships` are removed, and their `events` rows retain `actor_user_id` with personal email/name keys scrubbed from `payload`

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

### Requirement: Studio is the only browser surface
Every stack SHALL serve Macy Studio at `/` through `uvicorn engine.api.app:create_api_app --factory` and SHALL NOT run Streamlit; `/studio/*` SHALL redirect to `/` with its query (`ADR-041` §3 ends, `M16-03`).

#### Scenario: Studio at root
- **WHEN** a browser opens `/` or an old `/studio/?invite=…` link
- **THEN** Studio serves the SPA at `/`, and the old link redirects to `/?invite=…`
- **Tests:** `tests/test_m16_03_studio_cutover.py::test_spa_serves_at_root_and_old_studio_links_redirect`

#### Scenario: Pocket runs Studio and its worker
- **WHEN** Pocket starts with `EMBEDDED_WORKER=true`
- **THEN** the `macy` container migrates, serves Studio with uvicorn, and the API starts the embedded worker
- **Tests:** `tests/test_m16_03_studio_cutover.py::test_pocket_serves_studio_with_embedded_worker`, `tests/test_m16_03_studio_cutover.py::test_api_starts_the_embedded_worker`

#### Scenario: No stack runs Streamlit
- **WHEN** an operator renders any Compose file or builds the image
- **THEN** no service runs Streamlit or publishes `8501`, Team `studio` migrates before serving, and Caddy sends every non-MCP path to `studio:8000`
- **Tests:** `tests/test_m16_03_studio_cutover.py::test_no_stack_runs_streamlit`, `tests/test_m16_03_studio_cutover.py::test_team_studio_migrates_and_caddy_sends_the_rest_to_studio`, `tests/test_m16_03_studio_cutover.py::test_image_runs_studio`

### Requirement: No Streamlit runtime or separate sign-in
The repository SHALL NOT ship `app.py`, `.streamlit/`, the `streamlit` dependency, or the Streamlit sign-in (`engine/auth.py`, `/oauth2callback`, `AUTH_COOKIE_SECRET`, `AUTH_REDIRECT_URI`); Studio sign-in (`ADR-040`) SHALL be the only sign-in, with one login rate-limit store (`M16-03`).

#### Scenario: Streamlit removed
- **WHEN** an operator installs or builds Macy
- **THEN** no file, dependency, or Compose service brings in Streamlit
- **Tests:** `tests/test_m16_03_remove_streamlit.py::test_streamlit_is_gone`

#### Scenario: One sign-in service
- **WHEN** an operator configures sign-in
- **THEN** only Studio settings exist, and one module keeps login attempts
- **Tests:** `tests/test_m16_03_remove_streamlit.py::test_one_sign_in_service`

#### Scenario: Parity gate
- **WHEN** Streamlit is removed
- **THEN** every Streamlit page in the `M16` parity table has a merged Studio screen
- **Tests:** `tests/test_m16_03_remove_streamlit.py::test_every_streamlit_page_has_a_studio_home`

### Requirement: Guides describe Studio only
`README.md`, the user, developer, and credentials guides, `docs/runbook.md`, and `F22` SHALL describe Studio (port `8000`, `/healthz`, `/api/v1/auth/google/callback`) and SHALL NOT tell readers to use Streamlit or its settings. The user guide, developer guide, and runbook SHALL follow `docs/templates/guide.md` (`M16-03`).

#### Scenario: No Streamlit instructions
- **WHEN** a reader follows a guide
- **THEN** no step names Streamlit, port `8501`, `AUTH_COOKIE_SECRET`, `AUTH_REDIRECT_URI`, `/oauth2callback`, or `secrets.toml`
- **Tests:** `tests/test_m16_03_guides.py::test_guide_describes_studio_only`

#### Scenario: Guides follow the template
- **WHEN** a reader opens the user guide, developer guide, or runbook
- **THEN** it starts with a reference bar and has a Quick Summary, a Mermaid diagram, and a troubleshooting table
- **Tests:** `tests/test_m16_03_guides.py::test_guide_follows_the_template`

#### Scenario: ADR-014 superseded
- **WHEN** a reader opens `ADR-014` or the ADR index
- **THEN** both show `Superseded by ADR-036`
- **Tests:** `tests/test_m16_03_guides.py::test_adr_014_is_superseded_by_adr_036`

### Requirement: Optional Railway deployment with one Caddy origin
The repository SHALL ship an optional Railway deployment: `railway.toml` for the `studio` service, and `infra/railway/` for the `caddy`, `mcp`, `worker`, and `backup` services. Every Macy service SHALL build `infra/Dockerfile`, `studio` and `mcp` SHALL use a `/healthz` health check, and the public `caddy` service SHALL keep the ADR-041 routes on one origin (`ADR-045`). The files SHALL hold no secrets and SHALL add no Python dependency (`M17-02`, `F20`).

#### Scenario: Railway service files build the shared image with health checks
- **WHEN** CI reads `railway.toml` and `infra/railway/*.toml`
- **THEN** `studio`, `mcp`, and `worker` build `infra/Dockerfile`, `studio` and `mcp` check `/healthz`, `studio` runs `python -m engine.migrations` before deploy, and `caddy` and `backup` build their own Dockerfiles in `infra/railway/`
- **Tests:** `tests/test_m17_02_railway_config.py::test_railway_services_build_from_infra_dockerfile_with_health`

#### Scenario: Railway Caddy keeps one origin
- **WHEN** CI reads `infra/railway/Caddyfile`
- **THEN** Caddy listens on `$PORT` with automatic HTTPS off, sends `/mcp*` and `/.well-known/oauth-protected-resource*` to `mcp.railway.internal:8765`, sends everything else to `studio.railway.internal:8000`, and sets HSTS
- **Tests:** `tests/test_m17_02_railway_config.py::test_railway_caddy_keeps_one_origin_routes`

#### Scenario: Railway files hold no secrets and add no dependency
- **WHEN** CI scans the Railway files and `pyproject.toml`
- **THEN** no file holds a password, token, or key value, and no Python dependency names Railway
- **Tests:** `tests/test_m17_02_railway_config.py::test_railway_adds_no_secrets_or_runtime_dependencies`

### Requirement: Migration step sets database role passwords
`python -m engine.migrations` SHALL set the `app` role password from `APP_DB_PASSWORD` and the `retention` role password from `RETENTION_DB_PASSWORD` after it applies migrations, and SHALL leave a role unchanged when its variable is not set (`M17-02`, `ADR-045`).

#### Scenario: Only roles with a password variable change
- **WHEN** the migration step runs with `APP_DB_PASSWORD` set and `RETENTION_DB_PASSWORD` not set
- **THEN** it runs `ALTER ROLE "app" PASSWORD …` with the quoted value, and does not change `retention`
- **Tests:** `tests/test_m17_02_railway_config.py::test_migrations_set_role_passwords_from_env`

### Requirement: Backups upload to an S3-compatible bucket
When `BACKUP_S3_URI` is set, `scripts/backup.sh` SHALL upload each verified dump to `<BACKUP_S3_URI>/<dump name>` with `aws s3 cp`, and SHALL clear `.last_backup_ok`, send the failure alerts, and exit non-zero when the upload fails or the `aws` CLI is missing (`M17-02`, `F20 AC4`).

#### Scenario: Dump reaches the bucket
- **WHEN** `scripts/backup.sh --once` runs with `BACKUP_S3_URI=s3://bucket/macy`
- **THEN** `aws s3 cp <dump> s3://bucket/macy/<dump name>` runs and `.last_backup_ok` names the dump
- **Tests:** `tests/test_m17_02_railway_config.py::test_backup_uploads_dump_to_s3_bucket`

#### Scenario: A failed upload fails the backup
- **WHEN** the `aws s3 cp` upload exits non-zero
- **THEN** `backup.sh --once` exits non-zero and `.last_backup_ok` is removed
- **Tests:** `tests/test_m17_02_railway_config.py::test_backup_fails_closed_when_s3_upload_fails`

### Requirement: OAuth post-deploy smoke check
`scripts/post_deploy_smoke.py --check-oauth` SHALL check that `/healthz` returns `200`, `/.well-known/oauth-protected-resource` returns `200` with RFC 9728 metadata, an unauthenticated `POST /mcp` returns `401` with a `WWW-Authenticate` header, and the root response sends `Strict-Transport-Security`, and SHALL exit non-zero when any check fails (`M17-02`, `F21`, `ADR-040`).

#### Scenario: A correct deployment passes
- **WHEN** `--check-oauth` runs against a deployment that meets all four checks
- **THEN** the script reports each check as passed and exits `0`
- **Tests:** `tests/test_m17_02_railway_config.py::test_check_oauth_passes_on_a_correct_deployment`

#### Scenario: A missing header fails the check
- **WHEN** the deployment omits `WWW-Authenticate` on the `401` or omits HSTS
- **THEN** the script names the missing header and exits `1`
- **Tests:** `tests/test_m17_02_railway_config.py::test_check_oauth_fails_without_www_authenticate_or_hsts`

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

### Requirement: CI boots the deployed Compose shapes and verifies route ownership
CI SHALL boot the Team stack and the Pocket `--profile mcp` stack, SHALL fail when any service is not healthy, and SHALL fail when a public route is not answered by the service that `ADR-041` assigns to it (`ADR-039`, `F20`).

#### Scenario: Misrouted Studio route is reported
- **WHEN** Caddy sends `/oauth/*`, `/api/*`, or `/studio/` to Streamlit
- **THEN** `scripts/stack_smoke.py team` names each misrouted probe and exits non-zero
- **Tests:** `tests/test_h2_02_stack_smoke.py::test_team_probes_name_every_misrouted_service_today`

#### Scenario: MCP that does not boot is reported
- **WHEN** the `mcp` container restarts or does not answer `POST /mcp` with `401` and `WWW-Authenticate`
- **THEN** the boot or probe step fails and the job prints the service logs
- **Tests:** `tests/test_h2_02_stack_smoke.py::test_pocket_probes_require_health_and_challenge`, `tests/test_h2_02_stack_smoke.py::test_unreachable_stack_reports_connection_failure`

#### Scenario: ADR-041 topology passes
- **WHEN** every route is answered by its `ADR-041` service
- **THEN** all probes pass and the script exits zero
- **Tests:** `tests/test_h2_02_stack_smoke.py::test_team_probes_pass_on_adr_041_topology`

### Requirement: Branch protection requires every CI job
The runbook SHALL give one branch-protection payload for `dev` and `main` that requires every job in `.github/workflows/ci.yml`, one approving review, and blocks force-push and deletion. A test SHALL fail when the payload checks and the CI jobs differ (`ADR-019`, `F20`).

#### Scenario: New CI job without a required check
- **WHEN** a job is added to `ci.yml` but not to the runbook payload
- **THEN** `test_required_checks_match_ci_jobs` fails
- **Tests:** `tests/test_h2_07_branch_protection.py::test_required_checks_match_ci_jobs`

#### Scenario: Protection settings
- **WHEN** the owner applies the payload
- **THEN** merges need 1 review and green, up-to-date checks; force-push and deletion are blocked
- **Tests:** `tests/test_h2_07_branch_protection.py::test_protection_needs_review_and_blocks_force_push_and_deletion`, `tests/test_h2_07_branch_protection.py::test_runbook_gives_commands_for_dev_and_main`
