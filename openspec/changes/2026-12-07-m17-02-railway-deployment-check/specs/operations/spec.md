# operations Delta Specification

## ADDED Requirements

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
