# Design — `M17-02` Railway with one Caddy origin

## Decisions

1. **One public origin (ADR-045).** A `caddy` service is the only public Railway service. Its Caddyfile copies the ADR-041 routes and reaches `studio` and `mcp` over Railway private networking (`<service>.railway.internal`). Railway terminates TLS, so Caddy listens on `$PORT` with `auto_https off`, trusts the forwarded headers, and still sends HSTS.
2. **Config as code per service.** Railway reads `railway.toml` for the service that uses the repository root (`studio`). The other services point to `infra/railway/<service>.toml` in their settings. Every service that runs Macy builds `infra/Dockerfile`; only the start command differs.
3. **Migrations as the pre-deploy step.** `studio` runs `python -m engine.migrations` with `AUTO_MIGRATE=true` and `MIGRATION_DATABASE_URL` set to the Railway owner URL. The step also sets the `app` and `retention` role passwords, so the services never connect with the schema's development passwords.
4. **Backups.** A `backup` service builds `infra/railway/Backup.Dockerfile` (`postgres:18-alpine` plus `aws-cli`) and runs the same `scripts/backup.sh`. `BACKUP_S3_URI` turns on the bucket upload; AWS CLI v2 reads `AWS_ENDPOINT_URL` for S3-compatible buckets.
5. **Smoke check.** `--check-oauth` reuses the existing helpers and adds header checks. It also passes `--insecure` through to the RFC 9728 request, which ignored it before.

```mermaid
flowchart TD
    Push["git push"] --> Build["Railway builds infra/Dockerfile"]
    Build --> Pre["studio pre-deploy: python -m engine.migrations\n(migrations + role passwords)"]
    Pre -->|"exit 0"| Deploy["Deploy studio, mcp, worker, caddy"]
    Pre -->|"exit != 0"| Keep["Previous deploy keeps running"]
    Deploy --> Health["Railway health check /healthz"]
    Health --> Smoke["post_deploy_smoke.py --check-mcp --check-oauth"]
```

## Risks

- **Private network address family:** older Railway environments use IPv6 only on the private network. Services bind `::` so both cases work.
- **Forwarded headers:** if Caddy did not trust the edge headers, Studio would see `http`. The Caddyfile trusts them because Caddy has no public port except through the Railway edge.
