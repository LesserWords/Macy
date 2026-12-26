# Runbook: Turnkey Team, Staging, and Production Operations

Use this runbook to deploy, monitor, back up, and restore Macy across solo, team, staging, and production hosts.

> **Reference:** [ADR-012](adr/ADR-012-docker-compose-and-hosting.md) · [ADR-030](adr/ADR-030-pocket-single-container-and-local-auth.md) · [ADR-039](adr/ADR-039-turnkey-team-deployment.md) · [F20](features/F20-operations.md) · [MCP Guide](MCP.md) · [M13 Plan](plans/M13.md)

## Quick Summary

- **One app service:** `studio` (Pocket: `macy`) runs the Studio API and SPA on port `8000`; Caddy sends `/mcp*` to `mcp` and everything else to `studio`. `/healthz` reports health.
- **Deploys are safe by default:** `scripts/deploy.sh` migrates once, probes `/healthz`, and rolls `studio`, `worker`, and `mcp` back on failure.
- **Recommended path:** Solo users run `compose.pocket.yaml`; teams run `compose.team.yaml`; staging and production use `compose.yaml` + `compose.prod.yaml`.

## Four-Tier Modular Deployment Matrix

Pick the smallest tier that matches your team.

```mermaid
flowchart LR
    T0["Tier 0: macy[core] --stateless\n0 Containers, 0 DB"] --> T1["Tier 1: compose.pocket.yaml\n2 Containers (db + macy)\nOptional: --profile mcp"]
    T1 --> T2["Tier 2: compose.team.yaml\nCoolify / Dokploy VPS\nHTTPS + RBAC + MCP + Backups"]
    T2 --> T3["Tier 3: compose.prod.yaml\nSplit Staging / Prod + CI Deploy"]
```

## Turnkey Team Deploy (Coolify or Dokploy on One 4 GB VPS)

Deploy [infra/compose.team.yaml](../infra/compose.team.yaml) once so marketers use a single HTTPS bookmark with zero CLI or SSH work.

1. Provision a 2 vCPU, 4 GB RAM Ubuntu VPS and install **Coolify** or **Dokploy**.
2. Point your DNS `A` record (`macy.yourdomain.com`) to the VPS IP address.
3. Create a **Docker Compose** resource in Coolify or Dokploy pointing to `infra/compose.team.yaml`.
4. Set `DOMAIN=macy.yourdomain.com` (and optional `GOOGLE_CLIENT_ID` / `GOOGLE_CLIENT_SECRET`) in the dashboard environment form.
5. Click **Deploy** to start Caddy auto-HTTPS, PostgreSQL 18, auto-migrations, `team-collab`, `/mcp`, and daily backups.
6. Open `https://macy.yourdomain.com`, complete the 3-step Setup Wizard, and invite teammates from **Team & Invites**.

## Option C — Railway Managed PaaS

Use Railway when you do not want to operate a VPS. This path is optional. It adds no Python dependency and does not change `macy[core]` or the Compose files ([ADR-045](adr/ADR-045-railway-single-caddy-origin.md)).

<details>
<summary><strong>Railway topology and setup (<code>staging</code> and <code>production</code>)</strong></summary>

One public `caddy` service keeps the `ADR-041` routes on one origin. Railway terminates TLS. All other services stay private.

```mermaid
flowchart LR
    Edge["Railway edge (TLS)"] --> Caddy["caddy (public)"]
    Caddy -->|"/mcp*, /.well-known/oauth-protected-resource*"| MCP["mcp :8765"]
    Caddy -->|"everything else"| Studio["studio :8000"]
    Studio --> PG[("PostgreSQL 18")]
    MCP --> PG
    Worker["worker"] --> PG
    Backup["backup"] --> PG
    Backup --> Bucket[("Bucket (S3 API)")]
```

1. Create one Railway project with two environments: `staging` and `production`.
2. Add a **PostgreSQL** database and a **Bucket**. Keep both private.
3. Add five services from this repository. Use these exact names, because Caddy calls `studio.railway.internal` and `mcp.railway.internal`. Set the config file for each service:

   | Service | Config file | Public |
   |---|---|---|
   | `studio` | `railway.toml` | No |
   | `mcp` | `infra/railway/mcp.toml` | No |
   | `worker` | `infra/railway/worker.toml` | No |
   | `caddy` | `infra/railway/caddy.toml` | Yes: generate a domain or add your custom domain |
   | `backup` | `infra/railway/backup.toml` | No |

4. Set these variables. Put shared values in **Shared Variables**. Never commit them.

   | Variable | Services | Value |
   |---|---|---|
   | `AUTO_MIGRATE` | `studio` | `true` (the pre-deploy step runs only when this is on) |
   | `MIGRATION_DATABASE_URL` | `studio` | `${{Postgres.DATABASE_URL}}` (owner URL) |
   | `APP_DB_PASSWORD`, `RETENTION_DB_PASSWORD` | `studio` | New random values. The pre-deploy step sets the role passwords from them. |
   | `DATABASE_URL` | `studio`, `mcp`, `worker` | `postgres://app:<APP_DB_PASSWORD>@${{Postgres.PGHOST}}:${{Postgres.PGPORT}}/${{Postgres.PGDATABASE}}` |
   | `RETENTION_DATABASE_URL` | `worker` | The same URL with the `retention` role |
   | `DOMAIN`, `MCP_PUBLIC_URL` | `studio`, `mcp` | The `caddy` domain, for example `https://macy.example.com` for `MCP_PUBLIC_URL` |
   | `APP_ENCRYPTION_KEY` | `studio`, `mcp`, `worker` | One key per environment. Keep a copy offline. |
   | `POSTGRES_HOST`, `POSTGRES_PORT`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB` | `backup` | The `Postgres` reference variables |
   | `BACKUP_S3_URI`, `AWS_ENDPOINT_URL`, `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`, `AWS_DEFAULT_REGION` | `backup` | The Bucket credentials, and `BACKUP_S3_URI=s3://<bucket>/macy` |

5. Deploy `staging`. Railway runs `python -m engine.migrations` before `studio` starts. A failed migration stops the deploy, and the old version stays live.
6. Run the smoke checks against the public domain. Both checks must pass before you promote to `production`:

   ```sh
   uv run python scripts/post_deploy_smoke.py --url https://<staging-domain> --check-mcp --check-oauth
   ```

7. Repeat steps 4–6 in `production` with its own secrets.

**Backups:** `backup` runs `scripts/backup.sh` daily. When `BACKUP_S3_URI` is set, each verified dump goes to the bucket. A failed upload clears `.last_backup_ok` and exits non-zero. To restore, download a dump with `aws s3 cp` and follow [Restore into a scratch database](#restore-into-a-scratch-database).

</details>

---

## Layout on the VPS (and local Compose parity)

```text
/opt/macy/staging/
  .env                         # mode 600, never in git (from .env.staging.example)
  infra/  db/  scripts/deploy.sh  scripts/backup.sh

/opt/macy/prod/
  .env                         # mode 600, never in git (from .env.prod.example)
  infra/  db/  scripts/deploy.sh  scripts/backup.sh
```

The Compose projects are `macy-staging` and `macy-prod` (`COMPOSE_PROJECT_NAME` in the env file). Shorthand used below:

```sh
# On the VPS (inside /opt/macy/staging or /opt/macy/prod, where the file is named .env):
cd /opt/macy/staging   # or /opt/macy/prod
dc()      { docker compose -p macy-staging --env-file .env -f infra/compose.yaml -f infra/compose.prod.yaml "$@"; }
dc_prod() { docker compose -p macy-prod    --env-file .env -f infra/compose.yaml -f infra/compose.prod.yaml "$@"; }

# From a local repo checkout (using .env.staging / .env.prod side by side):
dc()      { docker compose -p macy-staging --env-file .env.staging -f infra/compose.yaml -f infra/compose.prod.yaml "$@"; }
dc_prod() { docker compose -p macy-prod    --env-file .env.prod    -f infra/compose.yaml -f infra/compose.prod.yaml "$@"; }
```

## First-time VPS preparation

Minimum box: 2 vCPU, 4 GB RAM, 40 GB disk (ADR-012).

1. **Docker and a deploy user.** Install Docker Engine and the Compose plugin from Docker's apt repository. Create a `deploy` user in the `docker` group with key-only SSH; disable password login.
2. **Firewall.** Allow only ports `22` (or your SSH port), `80`, and `443`. The database port is never published by `compose.prod.yaml`; verify anyway (see [Verify exposure](#verify-exposure)).
3. **Unattended upgrades.** Run `apt install unattended-upgrades`, then `dpkg-reconfigure -plow unattended-upgrades`. Verify via `systemctl status unattended-upgrades` and `/var/log/unattended-upgrades/`.
4. **DNS.** Point `staging.<domain>` (and `<prod-domain>`) `A`/`AAAA` records at the VPS. Caddy obtains and renews TLS certificates automatically once `80`/`443` are reachable.
5. **Directory and secrets.** Create the target directory (`/opt/macy/staging` or `/opt/macy/prod`), copy the matching `.env.*.example` to `.env`, and restrict permissions:

   ```sh
   sudo install -d -o deploy -g deploy -m 750 /opt/macy/staging
   cd /opt/macy/staging
   # copy .env.staging.example -> .env (or .env.prod.example -> .env in /opt/macy/prod)
   chmod 600 .env
   ```

   Replace every `CHANGE_ME` placeholder before running `scripts/deploy.sh`:
   - `POSTGRES_PASSWORD`, `APP_DB_PASSWORD`, `RETENTION_DB_PASSWORD`: `openssl rand -hex 32` (distinct values per environment)
   - `APP_ENCRYPTION_KEY`: `python3 -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`
   - `DOMAIN=staging.<domain>`, `SMOKE_URL=https://staging.<domain>/healthz`, `APP_IMAGE=ghcr.io/<owner-lowercase>/macy`
   - If enabling the opt-in MCP HTTP server (`MCP_ENABLED=true`, `COMPOSE_PROFILES=mcp`): set `MCP_AUTH_TOKEN` (`openssl rand -hex 32`, minimum 32 chars) and `MCP_ACTOR_EMAIL` (pinned Macy owner email provisioned via `add-owner`)

6. **Google OAuth & Workspace Bootstrap.**
   - Optional Google sign-in: in Google Cloud Console, create a Web OAuth client with authorized redirect URI `https://<DOMAIN>/api/v1/auth/google/callback` (with a non-443 port, set `MCP_PUBLIC_URL=https://<DOMAIN>:<CADDY_HTTPS_PORT>` and use that origin).
   - Put `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET` into `.env`. Studio reads them at startup and shows **Continue with Google**.
   - Bootstrap the workspace, owner, brand profile, and shared sources via CLI:

   ```sh
   dc run --rm --no-deps studio macy create-workspace acme-demo \
     --name "Acme Demo" --pack general --timezone America/Sao_Paulo
   dc run --rm --no-deps studio macy add-owner acme-demo <owner-google-email>
   dc run --rm --no-deps studio macy seed-brand acme-demo
   # Use the workspace's pack: a run reads only the shared sources of that pack.
   dc run --rm --no-deps studio macy seed-sources --pack general
   ```

   Optionally import an existing blog archive so weekly reports flag covered topics (`macy import-sitemap <sitemap-url> --workspace acme-demo`; see [guides/developer-guide.md](guides/developer-guide.md)).

7. **GitHub Environments & Variables.**

   | Environment | Repository Variable | Environment Secrets & Variables |
   |---|---|---|
   | `staging` | `STAGING_DEPLOY_ENABLED=true`, optional `MCP_ENABLED=true` | Secrets: `STAGING_SSH_HOST`, `STAGING_SSH_USER`, `STAGING_SSH_KEY`, `STAGING_SSH_KNOWN_HOSTS` (`ssh-keyscan -t ed25519 <host>`, verify fingerprint), optional `STAGING_MCP_AUTH_TOKEN`; Optional var: `STAGING_SSH_PORT` |
   | `production` (`M5-01`, `M5-06`) | `PROD_DEPLOY_ENABLED=true`, optional `MCP_ENABLED=true` | Secrets: `PROD_SSH_HOST`, `PROD_SSH_USER`, `PROD_SSH_KEY`, `PROD_SSH_KNOWN_HOSTS`, `PROD_PLAYWRIGHT_STORAGE_STATE` (optional saved OIDC JSON for authenticated J1 smoke), optional `PROD_MCP_AUTH_TOKEN` (`--check-mcp`); Var/Secret: `PROD_APP_URL` (`https://<prod-domain>`), optional `PROD_SSH_PORT` |

   For `production`, also populate monitoring keys in `/opt/macy/prod/.env` (`SENTRY_DSN`, `HEARTBEAT_URL`, `BACKUP_HEARTBEAT_URL`, `BACKUP_ALERT_URL`).

8. **Dry check on the box** (makes no changes):

   ```sh
   sh scripts/deploy.sh --preflight-only
   ```

## Deploy

- **Staging (automatic):** Merge to `main`. `.github/workflows/deploy.yml` builds `ghcr.io/<owner>/macy:<git-sha>` (plus `:staging`), ships the release bundle to `/opt/macy/staging`, and runs `scripts/deploy.sh` over SSH.
- **Production (tag-triggered, `M5-01` / `F20 AC3`):** Push a `v*` tag (e.g., `git tag v0.1.0 && git push origin v0.1.0`) or trigger `workflow_dispatch` with `target=production`.
  1. `build-prod` pushes `:<tag>`, `:<git-sha>`, and `:prod`.
  2. `deploy-prod` deploys `/opt/macy/prod` via `scripts/deploy.sh`, then runs `uv run python scripts/post_deploy_smoke.py --url "$PROD_APP_URL"` (`--require-auth` when `PROD_PLAYWRIGHT_STORAGE_STATE` is set) to verify Studio `/healthz` and read-only **Workspace Settings → Campaign** (J1) rendering.
  3. If post-deploy smoke fails and a previous image tag was recorded, `deploy-prod` re-deploys that previous tag and marks the workflow run as failed.

**Cut a release:**

1. Open `release/vX.Y.Z` from `dev`.
2. On the release branch, bump the version. Write the red test first (`test(red): require version X.Y.Z`). Then commit `chore(release): bump version` (`pyproject.toml`, `engine/__init__.py`, `docs/plans/ROADMAP.md`).
3. If `main` has commits that `dev` lacks (earlier version bumps), merge `main` into the release branch.
4. Open a PR into `main`. Merge it with a merge commit, not a squash, as for PRs into `dev` (ADR-019); release merges keep history. When the repository variable `STAGING_DEPLOY_ENABLED` is `true`, the merge deploys staging (see Staging above; `deploy.yml` jobs `build` and `deploy`).
5. After the staging deploy finishes, run `e2e-live.yml` with `workflow_dispatch` (ADR-019). Continue only if it passes. Leave `staging_url` empty: the run then tests the repository variable `STAGING_APP_URL`. It must run after the merge.
6. The owner publishes the GitHub release: `gh release create vX.Y.Z --target main`. This tags the merge commit. The tag push deploys production when the repository variable `PROD_DEPLOY_ENABLED` is `true` (see Production above).
7. Open a PR that merges `main` back into `dev`. `dev` is protected. This keeps the next release from conflicting.

`scripts/deploy.sh` executes in order: preflight (env mode `600`, required variables, no `CHANGE_ME`) → image pull → start `db` → **migrate once** → apply `app`/`retention` DB role passwords → recreate `studio`, `worker`, `caddy`, `backup` → probe Studio `/healthz` through Caddy → roll back on failure.

Manual deploy of a specific tag from the VPS:

```sh
cd /opt/macy/staging   # or /opt/macy/prod
echo "$GHCR_TOKEN" | docker login ghcr.io -u <github-user> --password-stdin   # read:packages token
APP_TAG=<git-sha> sh scripts/deploy.sh
docker logout ghcr.io
```

Exit status `0` means the new version is healthy; non-zero means failure (inspect the last `deploy:` lines).

## Failure behaviour

| Failure | Result |
|---|---|
| Preflight (missing file, wrong mode, placeholder) | Exits before touching containers |
| Image pull fails | Exits before touching containers |
| Migration fails | Exits; running `studio`/`worker`/`caddy` stay on old version |
| New containers unhealthy, or smoke test fails | `studio` and `worker` (and `mcp` when enabled) roll back to previous tag; exits non-zero |
| First deploy fails | Nothing to restore; stack remains up for inspection |

Migrations are forward-only. A rollback restores the previous application image, not the schema, so migrations must remain backward-compatible with the prior release (`squawk` enforces non-blocking DDL; avoid dropping or renaming columns in the same release that stops reading them).

## Rollback

Redeploy a known-good tag (already-applied migrations are a no-op), or use `--rollback` to restore `studio`, `worker`, and `mcp` (when `MCP_ENABLED=true`) without re-running `migrate`:

```sh
dc images studio                        # show current tag
docker image ls 'ghcr.io/<owner>/macy'  # inspect cached tags on host
APP_TAG=<previous-git-sha> sh scripts/deploy.sh          # full deploy path
sh scripts/deploy.sh --rollback <previous-git-sha>       # targeted rollback (skips migrate)
```

- **Live VPS rollback rehearsal:** _not yet rehearsed on the live VPS_.
- **Local `macy-prod` Compose rehearsal (`2026-11-10`):** Verified automatic failed-smoke rollback (`0.1.0` → `0.0.9-prev`), `scripts/post_deploy_smoke.py --url https://localhost:8443 --insecure`, workspace bootstrap CLI, scrubbed Sentry envelope capture, and `scripts/backup.sh` failure alert webhook (see [docs/plans/M5.md](plans/M5.md) and `M2-06` in [docs/plans/M2.md](plans/M2.md)).
- **Local `macy-prod` + MCP Compose rehearsal (`2026-11-11`):** Verified `MCP_ENABLED=true` preflight (`CHANGE_ME` rejection + positive validation), isolated `compose.yaml` + `compose.prod.yaml` deploy (`0.0.9-prev` -> `0.1.0-mcp`) exposing only Caddy host ports, seeded Postgres workspace RBAC over HTTPS `/mcp` (`post_deploy_smoke.py --insecure --check-mcp`), automatic failed-smoke rollback across the app, `worker`, and `mcp` services, and migration-free `--rollback 0.0.9-prev`.

## Logs

```sh
dc ps                          # state and health of every service
dc logs -f --tail=200 studio   # Studio API + SPA
dc logs -f --tail=200 worker   # queue & webhook worker
dc logs --tail=200 caddy       # TLS and reverse proxy
dc logs --tail=200 db          # PostgreSQL logs
journalctl -u docker --since "1 hour ago"
```

## Restart

```sh
dc restart studio         # Studio only
dc restart worker
dc up -d --no-build       # reconcile containers to current compose files
dc down                   # stop containers while preserving DB and TLS volumes
```

Never run `dc down -v` on a host with data you need: it deletes database and Caddy certificate volumes.

## Verify exposure

From an external machine:

```sh
nmap -Pn -p 22,80,443,5432,8000,8765 staging.<domain>   # expect 5432, 8000, and 8765 closed/filtered
curl -sI https://staging.<domain>/healthz                # expect HTTP 200 over HTTPS
curl -s -o /dev/null -w '%{http_code}\n' -X POST \
  -H 'Content-Type: application/json' -d '{"jsonrpc":"2.0","id":1,"method":"ping"}' \
  https://staging.<domain>/mcp                          # expect HTTP 401 when MCP_ENABLED=true
```

On the host: `dc ps --format '{{.Name}} {{.Ports}}'` must show published ports for `caddy` only.

## Deployed-Shape Smoke Test (`H2-02`)

CI job `stack-smoke` boots the Team stack and the Pocket `--profile mcp` stack, then probes each public route. Each probe checks that the service named in `ADR-041` answers. The job is green since `H1-04`; `H2-07` makes it a required check. CI adds `infra/compose.smoke.yaml` and `infra/compose.smoke-pocket.yaml`, so the stacks publish free loopback ports (#340).

```mermaid
flowchart LR
    Boot["docker compose up --wait"] --> Probe["scripts/stack_smoke.py"]
    Probe -->|"/mcp, protected-resource metadata"| MCP["mcp"]
    Probe -->|"/, /oauth/*, /api/*, AS metadata"| Studio["studio"]
```

Run it locally on free ports with an isolated project name:

1. Set `APP_IMAGE=macy-smoke`, `CADDY_HTTP_PORT=18080`, and `CADDY_HTTPS_PORT=18443`.
2. Run `docker compose -p macy-smoke -f infra/compose.team.yaml up -d --build --wait`.
3. Run `uv run python scripts/stack_smoke.py team --url https://localhost:18443 --insecure`.
4. Run `docker compose -p macy-smoke -f infra/compose.team.yaml down -v` to remove the throwaway stack.
5. For Pocket, set `MACY_PORT=18000` and `MACY_MCP_PORT=18765`, boot `infra/compose.pocket.yaml --profile mcp`, then run `stack_smoke.py pocket --url http://localhost:18765` and `stack_smoke.py pocket-studio --url http://localhost:18000`.

## Branch Protection (`H2-07`)

> **Reference:** [H2 plan](plans/H2.md#h2-07) · [CI workflow](../.github/workflows/ci.yml) · [ADR-043](adr/ADR-043-red-commit-evidence.md) · `tests/test_h2_07_branch_protection.py`

Protect `dev` and `main` with the same settings. Only the product owner changes repository settings; an agent session does not.

- **Required checks:** every job in `ci.yml`: `check`, `test`, `web`, `openspec-validate`, `compose-config`, `stack-smoke`, `red-evidence`, `squawk`. The branch must be up to date with its base (`strict`).
- **Draft PRs:** `test`, `stack-smoke` and `red-evidence` skip drafts, and a skipped required check counts as passed. They run when the PR is marked **Ready for review**; wait for that run before you merge.
- **Push runs on `dev`:** a merge commit with the tree of its second parent, where `test` and `stack-smoke` passed, skips those two jobs (`scripts/ci_push_gate.py`, #246). Every other push runs in full, and so does every push to `main`. The gate adds no job, so the required checks stay the same.
- **Reviews:** 1 approving review; a new push dismisses old approvals.
- **No force-push and no deletion.**
- **Admins:** `enforce_admins` is `false`. A sole maintainer cannot approve their own PR, so the owner merges with `gh pr merge --admin` after all checks pass. Standing owner approval (2026-12-21): the orchestrating agent session may run `gh pr merge <n> --merge --admin` without asking each time, only when every required check has passed, the PR is mergeable and the PR's `macy-code-reviewer` verdict is "ready for owner merge"; it then runs `scripts/close_merged_issues.py <pr>` (§6.1). Anything else (a failing or pending check, an open block/high finding, a PR from someone else) still waits for the owner.

Save this payload as `branch-protection.json`. The test fails when the check list and the `ci.yml` jobs differ, so add a new CI job here in the same PR.

```json
{
  "required_status_checks": {
    "strict": true,
    "checks": [
      {"context": "check"},
      {"context": "test"},
      {"context": "web"},
      {"context": "openspec-validate"},
      {"context": "compose-config"},
      {"context": "stack-smoke"},
      {"context": "red-evidence"},
      {"context": "squawk"}
    ]
  },
  "enforce_admins": false,
  "required_pull_request_reviews": {
    "required_approving_review_count": 1,
    "dismiss_stale_reviews": true
  },
  "restrictions": null,
  "allow_force_pushes": false,
  "allow_deletions": false
}
```

Apply it, then read it back:

```sh
gh api -X PUT repos/LesserWords/Macy/branches/dev/protection --input branch-protection.json
gh api -X PUT repos/LesserWords/Macy/branches/main/protection --input branch-protection.json
gh api repos/LesserWords/Macy/branches/dev/protection --jq '.required_status_checks.checks[].context'
```

## Team Stack Boot Order (`H1-04`)

> **Reference:** [ADR-041](adr/ADR-041-studio-serving-topology.md) · [H1-04](plans/H1.md#h1-04) · `infra/compose.team.yaml`

```mermaid
flowchart LR
    DB["db"] --> Studio["studio: migrations, then uvicorn"]
    Studio -->|"healthy"| Worker["worker (--worker loop)"]
    Studio -->|"healthy"| MCP["mcp (resource server)"]
    Studio -->|"healthy"| Caddy["caddy"]
```

1. `studio` applies pending migrations (`python -m engine.migrations`) before uvicorn starts. The migrations create the `app` database role, so other services start only after `studio` is healthy.
2. `worker` runs `python -m engine --worker`. Without `--worker`, the process exits and no queued run is processed. In Pocket mode (the Team stack), `worker` and `mcp` read the instance key from `/data/.macy_secrets.json`, which only `studio` creates. If the file is missing and `APP_ENCRYPTION_KEY` is not set, they stop with `Start Studio first`.
3. `studio` serves `/api/*`, `/oauth/*`, `/healthz`, the SPA at `/`, and the authorization-server metadata. `mcp` serves `/mcp*` and the protected-resource metadata.
4. Solo Pocket follows the same rule: `macy` migrates at boot, and `--profile mcp` waits until `macy` is healthy. `macy` creates the instance key, and `mcp` only reads it.

## MCP Server (`M5-06`, opt-in)

The `mcp` service (`profiles: ["mcp"]`) runs `macy mcp --transport streamable-http --host 0.0.0.0 --port 8765` inside the internal Docker network, proxied at `/mcp*` by Caddy (`Caddyfile`). See [MCP.md](MCP.md) for AI client JSON snippets and error codes.

1. **Enable on staging or prod:**
   - Generate a bearer token (`openssl rand -hex 32`) and set `MCP_ENABLED=true`, `COMPOSE_PROFILES=mcp`, `MCP_AUTH_TOKEN=<token>`, and `MCP_ACTOR_EMAIL=<owner-email>` in `/opt/macy/<env>/.env` (`chmod 600 .env`).
   - Confirm `<owner-email>` exists in `users` with workspace membership (`dc exec -T studio macy add-owner acme-demo <owner-email>`).
   - Set GitHub Actions variable `MCP_ENABLED=true` and environment secret `STAGING_MCP_AUTH_TOKEN` / `PROD_MCP_AUTH_TOKEN` so `deploy.yml` and `e2e-live.yml` execute `--check-mcp` and live MCP smoke tests automatically.
   - Deploy (`APP_TAG=<tag> sh scripts/deploy.sh`): preflight rejects empty/`CHANGE_ME` `MCP_AUTH_TOKEN` or missing `MCP_ACTOR_EMAIL` before touching containers, starts `mcp`, and checks unauthenticated `POST /mcp -> 401`.
2. **Smoke check & inspect logs:**
   ```sh
   MCP_AUTH_TOKEN=<token> uv run python scripts/post_deploy_smoke.py --url https://<DOMAIN> --check-mcp
   dc logs -f --tail=200 mcp
   ```
3. **Token rotation:**
   - Generate a new token (`openssl rand -hex 32`), update `MCP_AUTH_TOKEN` in `/opt/macy/<env>/.env`, and run:
     ```sh
     dc --profile mcp up -d --no-build mcp
     MCP_AUTH_TOKEN=<new-token> uv run python scripts/post_deploy_smoke.py --url https://<DOMAIN> --check-mcp
     ```
   - Update `STAGING_MCP_AUTH_TOKEN` / `PROD_MCP_AUTH_TOKEN` in GitHub Secrets and distribute the new token to authorized MCP clients ([MCP.md](MCP.md)).
4. **Migration-free rollback:**
   ```sh
   sh scripts/deploy.sh --rollback <previous-tag>
   ```
   When `MCP_ENABLED=true`, `--rollback` restores `studio`, `worker`, and `mcp` to `<previous-tag>`, skips migrations, and re-runs the `/healthz` + `/mcp -> 401` smoke check.

## Secrets and rotation

- `.env` exists only on the host (mode `600`) and in your password manager.
- Google sign-in secrets (`GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`) live in `.env` and reach only the `studio` service.
- `APP_ENCRYPTION_KEY` accepts a comma-separated key list for zero-downtime rotation:
  1. Prepend the new key alongside the old one (`"<new>,<old>"`), deploy, and run:
     ```sh
     dc run --rm --no-deps studio macy rotate-key
     ```
     The command takes the keys from `APP_ENCRYPTION_KEY` and encrypts with the first one. The deploy must come first: from then on, each process saves with `<new>`. If a local MCP client has its own `APP_ENCRYPTION_KEY`, set it to `<new>,<old>` too and restart that client.
  2. Read the result. The command names each secret that it skipped (workspace and port of an app, or the id of a webhook) and then exits with an error.
  3. A skipped secret needs another key. Add that key at the end of the list in `.env` (`"<new>,<old>,<that key>"`) and run the command again. If that key is lost, save the app again in Studio and enter all its secrets. If you do not want one of these secrets any more, save another app for that port first and then this app again. With the API or `macy integrations set`, `null` in `secrets` clears a secret instead. For a webhook, delete it, add it again and give the new secret to its receiver. This also deletes its delivery history and the deliveries that wait.
  4. Check that the first key in the list is `<new>`, then run the command without `--workspace-id`. The rotation is complete when it names no skipped secret and says that the values open with the first key. An error that they already open with the first key is correct here, because `<new>` is the first key. Two counts of 0 without a skipped secret mean that nothing is stored: check that the command uses the correct database. Then remove only the keys after `<new>` from `.env` and from each local MCP client, and deploy again.
  5. Keep each earlier key in the password manager until the last backup from before that run expires. A restored backup needs it.
  - **Keys only in the list:** the command has no option for a key. Thus no key goes into the shell history or the process list. Edit `.env` in an editor.
  - **An app or a webhook needs a key that you already removed:** put that key back after the current one (`"<current>,<earlier>"`), deploy, and do steps 1 to 4 with that list.
  - **A leaked key:** a rotation is not enough. The leaked key still opens each copy of the database from before the rotation, backups included. Rotate, then replace the credentials of each connected app at its vendor, and delete and add each webhook to get a new secret.
  - **The Pocket and Team stacks** keep the key list in `/data/.macy_secrets.json`, not in `.env`. See [Rotate the key in Pocket mode](#rotate-the-key-in-pocket-mode).
- The GHCR pull token in CI is the workflow's short-lived `GITHUB_TOKEN` piped over SSH stdin; no long-lived registry credentials are stored on the host.
- Staging and production never receive `MACY_TEST_USER_EMAIL`; users sign in to Studio with a password or Google.

## Encrypt plugin credentials

Macy stores plugin credentials in the encrypted `secrets` column. Do this procedure one time after you deploy the version that has the `encrypt-credentials` command. Do it again after you restore an older backup, or after a rollback to an older version. Apps continue to work before you run the command.

Coolify and Dokploy set their own Compose project name: add `-p <project>` to the `docker compose` command.

The commands are for staging. For production, use `dc_prod` and `-d macy_prod`. For Pocket, set these names first, then use the commands with `macy` in place of `studio` and `worker`. Studio is not available until step 8:

```sh
dc() { docker compose -f infra/compose.pocket.yaml "$@"; }
```

For the team stack, use `-f infra/compose.team.yaml` in the same way, and keep the service names.

For a managed database, run the SQL as the table owner in the database console, and run the `macy` commands in the `studio` service.

1. Stop the worker. A webhook delivery reads its event when it is sent, so do not resend a delivery in Studio before step 8:

   ```sh
   dc stop worker
   ```

2. List the apps to change. The output has field names, not values. Keep the list:

   ```sh
   dc run --rm --no-deps studio macy encrypt-credentials --check
   ```

3. Move the values:

   ```sh
   dc run --rm --no-deps studio macy encrypt-credentials
   ```

   You can run this command again without risk. If `rotate-key` runs at the same time, give both commands the same key list. A line with `FAILED` names a row that did not change:

   | Error | Action |
   |---|---|
   | `InvalidToken` | **Stop. Do not go to step 4.** The key that you gave does not open a credential that the row already has. Compare it with the `APP_ENCRYPTION_KEY` of the running app. If they are different, see "Wrong key" below. If they are the same, add the earlier key of this row after the current key (`"<current>,<earlier>"`) in `APP_ENCRYPTION_KEY`. The first key encrypts, so the current key must stay first. Run the command again. If that key is lost, save the app again and enter all its secrets. |
   | `ValueError` | Set a correct `APP_ENCRYPTION_KEY`. Run the command again. |
   | `Unknown settings: <names>` | The plugin does not declare these settings. Save the app again in **Connected Apps**. Then rotate a credential that was in one of them. |
   | `Credentials not typed as SecretStr: <names>` | Install a version of the plugin that types these settings as `SecretStr`. Run the command again. Then rotate these credentials. |
   | `User name or password in an address: <names>` | Save the app again in **Connected Apps** with an address that has neither. Then change that password at the server. If the server needs one, put a proxy without a password in front of it, on a private network. |
   | `Invalid settings: <field>: <reason>` | Correct the field in **Connected Apps** and save the app. |
   | `IntegrationMissing` | Install the plugin again, or select another plugin for this port in **Connected Apps**. |

   **Wrong key.** The command cannot know that a valid key is not the key of the app. It reports `InvalidToken` only for a row that already has an encrypted credential. It encrypts each other row with the wrong key and shows no error, and the app cannot read these credentials. Keep the wrong key, and do these steps:

   1. Set `APP_ENCRYPTION_KEY` to `"<app key>,<wrong key>"`. The key of the app must be first, because the first key encrypts. If your key list is in the Pocket key file, write this list into the file: steps 1 to 3 of [Restore the key file](#restore-the-key-file). Here the key of the app is always first, also when that section gives another order.
   2. Run `dc run --rm --no-deps studio macy rotate-key`. An error that the values already open with the first key is correct here: the wrong key encrypted nothing. If the command names a skipped secret, do step 3 of [Secrets and rotation](#secrets-and-rotation).
   3. Remove the wrong key from the list. If the list is in the Pocket key file, do steps 2 and 3 of [Restore the key file](#restore-the-key-file) again with only the key of the app, then delete each `.macy_secrets.damaged-…` file. Then run `dc run --rm --no-deps studio macy encrypt-credentials` again.

   In Pocket, **Connected Apps** is not available before step 8. Do its actions after step 8, then do the procedure again.

4. Do step 2 again. The list must be empty, or, in Pocket, have only rows that you must correct in **Connected Apps**. A row with a plugin that you must update also stays. `--check` tells you when `APP_ENCRYPTION_KEY` is not set, but it does not test the key.
5. Count the audit events to clean. Keep the list of workspaces:

   ```sh
   dc exec -T db psql -U owner -d macy -c "SELECT workspace_id, count(*), min(occurred_at), max(occurred_at) FROM events WHERE type = 'settings.changed' AND entity_type = 'integration' AND COALESCE(payload #>> '{before,settings,service_account_json}', payload #>> '{before,settings,client_secret}', payload #>> '{before,settings,refresh_token}', payload #>> '{after,settings,service_account_json}', payload #>> '{after,settings,client_secret}', payload #>> '{after,settings,refresh_token}') IS NOT NULL GROUP BY workspace_id;"
   ```

6. Clean these events:

   ```sh
   dc exec -T db psql -U owner -d macy -c "UPDATE events SET payload = payload #- '{before,settings,service_account_json}' #- '{before,settings,client_secret}' #- '{before,settings,refresh_token}' #- '{after,settings,service_account_json}' #- '{after,settings,client_secret}' #- '{after,settings,refresh_token}' WHERE type = 'settings.changed' AND entity_type = 'integration' AND COALESCE(payload #>> '{before,settings,service_account_json}', payload #>> '{before,settings,client_secret}', payload #>> '{before,settings,refresh_token}', payload #>> '{after,settings,service_account_json}', payload #>> '{after,settings,client_secret}', payload #>> '{after,settings,refresh_token}') IS NOT NULL;"
   ```

7. Do step 5 again. The list must be empty.
8. Start the worker:

   ```sh
   dc start worker
   ```

9. Rotate the credentials of each workspace in the lists of steps 2 and 5:
   1. Create a new service account key, or a new client secret and refresh token, in the Google Cloud console.
   2. Save it in **Connected Apps**.
   3. Choose **Test**.
   4. Revoke the earlier credential.

   To remove a stored credential and not replace it, send `null`: `macy integrations set` with the app's current `--settings` and `--secrets '{"<field>": null}'`. If the workspace inherits this port, the app can then use the parent's key: remove the link to stop that. At the default address of an app, the key in the operator's environment can apply.
10. If a workspace in the list of step 5 has a `settings.changed` webhook, ask its receiver to delete these fields from stored copies.

Backups keep earlier data until they expire. Audit events older than 24 months are not in the list of step 5. Thus, also rotate a Search Console credential that was in use before this version and is not in these lists.

## Two projects on one host

Both `macy-staging` and `macy-prod` share `compose.yaml` + `compose.prod.yaml` and run cleanly side by side locally or on a single VPS:

- Each project uses its own env file (`COMPOSE_PROJECT_NAME=macy-staging` vs `macy-prod`), database (`macy` vs `macy_prod`), volumes (`macy-staging_db_data` vs `macy-prod_db_data`), and Google sign-in credentials.
- Neither project exposes PostgreSQL (`5432`) or raw Studio (`8000`).
- Assign distinct `CADDY_HTTP_PORT`/`CADDY_HTTPS_PORT` values when sharing one host (for example `80`/`443` for staging and `8080`/`8443` for local prod testing, or route both domains through an edge proxy).
- When running `scripts/deploy.sh` locally with a prebuilt image and Caddy's self-signed localhost certificate, pass `SKIP_PULL=1 SMOKE_INSECURE=1`.

## Scheduled weekly runs and nightly purge (cron wiring)

The `worker` container (`python -m engine --worker`) polls PostgreSQL every `15 s` for queued manual runs (**Run now**), compiles reports, and delivers outbound webhooks, **but the container image does not bundle or start `supercronic`**. Generate schedule definitions with `macy crontab` and run them via host cron or an external Supercronic container:

```sh
# 1. Inspect generated cron entries (workspace-timezone campaign schedules + 02:00 UTC purge):
dc_prod exec -T studio macy crontab

# 2. Example host crontab entries for /opt/macy/prod:
# Weekly Monday 09:00 workspace time:
0 9 * * 1 cd /opt/macy/prod && \
  docker compose -p macy-prod --env-file .env -f compose.yaml -f compose.prod.yaml \
  exec -T studio macy run-week --workspace acme-demo

# Nightly 02:00 UTC retention purge (container already injects RETENTION_DATABASE_URL):
0 2 * * * cd /opt/macy/prod && \
  docker compose -p macy-prod --env-file .env -f compose.yaml -f compose.prod.yaml \
  exec -T studio macy purge
```

## Backups and restore (M4-06, F20 AC4)

### Nightly `pg_dump` and offsite retention

- The `backup` service in `compose.prod.yaml` runs `scripts/backup.sh`, which executes `pg_dump -Fc` every 24 hours (`BACKUP_INTERVAL_SECONDS=86400`), verifies archives with `pg_restore --list`, copies dumps to `/offsite` (`OFFSITE_BACKUP_PATH` + optional `OFFSITE_SYNC_CMD`), and prunes files older than `BACKUP_RETENTION_DAYS` (14 days) in both `/backups` and `/offsite`.
- Trigger an immediate backup manually:

  ```sh
  dc exec backup sh /usr/local/bin/backup.sh --once
  ```

### One-time correction of old ingested documents

An older ingest stored each document as fetched and verified, although the caller supplied its text. `macy correct-ingested-documents` marks these documents as not fetched and unverified. Do this before the clean-up of duplicate documents, so that its list shows the correct marks.

1. Trigger a backup: `dc exec backup sh /usr/local/bin/backup.sh --once`.
2. Wait until no run, import or ingest is active.
3. Save the dry run: `dc run --rm -T --no-deps studio macy correct-ingested-documents > correct-dry-run.txt`.
4. Read the file. A dry run changes nothing.
5. Apply the list: `dc run --rm -T --no-deps studio macy correct-ingested-documents --apply > correct-applied.txt`.
6. Keep both files. They are the only record of the changed documents.

- To correct one workspace only, add `--workspace-id <uuid>`.
- `date … removed` means that the date was the ingest time, within five minutes. `date … kept` means that the date came from the caller.
- `fetched before the ingest` means that Macy fetched the page first. An older ingest then replaced its text and date, so the correction applies to it too.
- A brief no longer takes such a page as evidence from its source, until Macy fetches it again.
- A document with stored details does not change, because Macy fetched it last.
- After an error, for example a deadlock, repeat step 5 only. Do not repeat step 3: workspaces before the error stay corrected, and only the first dry-run file lists them.
- A second run finds nothing to correct.
- A stored quality report does not change. The next evaluation of a draft that cites such a document shows the warning.
- That evaluation can change a draft from "needs changes" (source too old) to a pass with a minor warning. Macy never checked that date, so it no longer counts.

### One-time clean-up of duplicate documents

An older ingest could store a page under a non-canonical address, so the page got a second document. `macy dedupe-documents` moves the research records and citations to one document and removes the others. It works in one transaction for each workspace.

1. Trigger a backup: `dc exec backup sh /usr/local/bin/backup.sh --once`.
2. Run the dry run: `dc run --rm --no-deps studio macy dedupe-documents`.
3. Read the list. A dry run changes nothing.
4. Stop the worker: `dc stop worker`.
5. Apply the list: `dc run --rm --no-deps studio macy dedupe-documents --apply`.
6. Start the worker: `dc start worker`.

Each line shows the title, text length, fetch status and date status of both copies.

An older ingest stored each document as fetched and verified. It used the ingest time when the caller gave no date. The clean-up ignores that status and that date when it compares two copies. It does not change them on the copy that stays; `macy correct-ingested-documents` does.

`Skipped` means that both documents stay, and it names the reason:

- The removed copy has a better fetch status or date, or text or details that the kept copy does not.
- The addresses differ after `#`, so they can be different pages.
- One run holds an idea on each copy, or on a record that cannot be read.
- One run holds other facts, entities or another summary for each copy.

### Separate manual backup of `APP_ENCRYPTION_KEY`

- Database dumps store Fernet ciphertext in `workspace_integrations.secrets` and `webhook_subscriptions.secret`.
- **Mandatory manual step:** Store `APP_ENCRYPTION_KEY` in your password manager separately from the VPS and offsite backups whenever it is generated or rotated. Without it, a restored database cannot decrypt integration secrets or webhook signing keys.

### Restore into a scratch database

Recover or verify the latest offsite dump into `macy_restore_scratch`:

```sh
DUMP_FILE=$(dc exec -T backup sh -c 'ls -1t /offsite/macy_*.dump | head -n 1')
dc exec -T db psql -U owner -d postgres -c "DROP DATABASE IF EXISTS macy_restore_scratch;"
dc exec -T db psql -U owner -d postgres -c "CREATE DATABASE macy_restore_scratch OWNER owner;"
dc exec -T backup sh -c \
  "PGPASSWORD=\$POSTGRES_PASSWORD pg_restore -h db -U owner -d macy_restore_scratch --no-owner --no-privileges $DUMP_FILE"
```

Compare row counts between live and restored databases (replace `-d macy` with `-d macy_prod` in prod):

```sh
ROW_COUNT_SQL="SELECT 'workspaces' AS tbl, count(*) FROM workspaces
  UNION ALL SELECT 'users', count(*) FROM users
  UNION ALL SELECT 'campaigns', count(*) FROM campaigns
  UNION ALL SELECT 'documents', count(*) FROM documents
  UNION ALL SELECT 'events', count(*) FROM events
  ORDER BY tbl;"
dc exec -T db psql -U owner -d macy -c "$ROW_COUNT_SQL"
dc exec -T db psql -U owner -d macy_restore_scratch -c "$ROW_COUNT_SQL"
```

### Recorded restore rehearsal (M4-06)

- Rehearsed `2026-11-09` in Docker Compose (`postgres:18-alpine`): `scripts/backup.sh --once` wrote a verified dump to `/backups` and `/offsite`, pruned `>14`-day dumps, restored cleanly into `macy_restore_scratch`, and matched row counts 100% across all tables.

## Reset shared sources

Shared pack sources (`workspace_id IS NULL`) must match `packs/industries/<pack>/sources.yaml`. Do these steps once, after the version that adds the per-workspace switch (`F04 AC12`) is live. Do them again if you roll back to an older version and then upgrade. The commands are for staging. For production, use `dc_prod` and `-d macy_prod`.

1. List the old changes. The command leaves out the switches that a workspace made for itself after the upgrade. The result has the original values, the actor and the time. Keep it in a private place and delete it after use:

   ```sh
   dc exec -T db psql -U owner -d macy -c "SELECT occurred_at, workspace_id, actor_user_id, entity_id, payload FROM events WHERE type = 'settings.changed' AND entity_type = 'source' AND payload->'before' <> 'null' AND payload->'before'->>'workspace_id' IS NULL AND payload->'after'->>'scope' IS DISTINCT FROM 'workspace' ORDER BY occurred_at;"
   ```

2. List the shared sources and compare each row with the `sources.yaml` file of its pack:

   ```sh
   dc exec -T db psql -U owner -d macy -c "SELECT id, industry_pack, name, domain, url, feed_url, fetch_mode, tier, role, locales, topics, enabled FROM sources WHERE workspace_id IS NULL ORDER BY industry_pack, domain;"
   ```

3. Clear each row whose domain is not in the `sources.yaml` file of its own `industry_pack`. Do not delete the row, because documents can point to it:

   ```sh
   dc exec -T db psql -U owner -d macy -c "DELETE FROM workspace_source_overrides WHERE source_id = '<id>'; UPDATE sources SET enabled = false, name = 'Removed source', domain = id || '.invalid', url = 'https://removed.invalid/', feed_url = NULL, fetch_mode = 'site_search', topics = '{}' WHERE workspace_id IS NULL AND id = '<id>';"
   ```

   The row stays in Settings as **Removed source** for workspaces of its pack, and an admin can switch it on again. It then finds nothing, because its domain does not exist.

4. Reset the other rows. Run this command for each `industry_pack` in the list:

   ```sh
   dc run --rm --no-deps studio macy seed-sources --pack <slug>
   ```

   A source that a workspace switched off before the upgrade comes on again. Tell the workspaces that step 1 shows.

5. Do step 2 again. Make sure that each enabled row matches the `sources.yaml` file of its pack.
6. Examine the documents that Macy collected from each changed row after the time of its change. Briefs can still use them as evidence:

   ```sh
   dc exec -T db psql -U owner -d macy -c "SELECT workspace_id, id, title, url, fetched_at FROM documents WHERE source_id = '<id>' ORDER BY fetched_at;"
   ```

   If a document is bad, detach it from the source. Briefs for other ideas then stop using it as evidence:

   ```sh
   dc exec -T db psql -U owner -d macy -c "UPDATE documents SET source_id = NULL WHERE id = '<id>';"
   ```

7. List the ideas that came from each bad document. A brief for such an idea always uses the document, also after you detach it:

   ```sh
   dc exec -T db psql -U owner -d macy -c "SELECT o.workspace_id, o.id AS idea, o.status, o.angle, b.id AS brief, b.version FROM research_records r JOIN opportunities o ON o.workspace_id = r.workspace_id AND o.record_id = r.id LEFT JOIN briefs b ON b.workspace_id = o.workspace_id AND b.opportunity_id = o.id WHERE r.document_id = '<id>' ORDER BY o.created_at;"
   ```

   - Status `scored`: ask the workspace to reject the idea.
   - Status `approved`: the workspace cannot reject it. Do not make a new brief for it. Examine its briefs and drafts. Decline each draft that waits for review and uses the document. Do not publish an approved draft that uses it.

   Then find each brief that cites the document, and examine it and its drafts too. If an article is already published, examine the published page:

   ```sh
   dc exec -T db psql -U owner -d macy -c "SELECT workspace_id, id AS brief, opportunity_id AS idea, version, created_at FROM briefs WHERE payload::text LIKE '%<id>%' ORDER BY created_at;"
   ```

## Switch a shared source off for everyone

A choice of a workspace wins over the shared row (`ADR-022`). This command switches the row off and deletes the choices that keep it on, in one transaction:

```sh
dc exec -T db psql -U owner -d macy -c "BEGIN; UPDATE sources SET enabled = false WHERE workspace_id IS NULL AND id = '<id>'; DELETE FROM workspace_source_overrides WHERE source_id = '<id>' AND enabled; COMMIT;"
```

- Set `enabled: false` for the source in `packs/industries/<pack>/sources.yaml` too. If you do not, the next seed switches it on again.
- An admin can switch the source on again for one workspace.

## Data retention and LGPD user anonymisation (M4-06, ADR-024, F20 AC7–AC8)

- **Nightly retention purge (`macy purge`):** Runs under the least-privilege `retention` database role (`RETENTION_DATABASE_URL`, pre-configured in `compose.prod.yaml`). Deletes `llm_payloads` `>90` days (retaining `usage_ledger`), nulls `documents.extracted_text` + stamps `text_purged_at` `>365` days (retaining metadata/hash), deletes `delivered`/`dead` `webhook_deliveries` `>30` days, deletes `events` `>24` months, and deletes `ai_proposals` `>90` days (open-chat AI edits; `anonymise-user` also clears the notes a user wrote):

  ```sh
  dc run --rm --no-deps studio macy purge
  ```

- **LGPD user deletion (`macy anonymise-user <email>`):** Replaces `users.email` with `deleted-<user_id>@anonymised.invalid`, clears `users.name`, removes `memberships`, and scrubs personal email/name keys from `events.payload` while preserving opaque `actor_user_id`:

  ```sh
  dc run --rm --no-deps studio macy anonymise-user user@example.com
  ```

## Live E2E testing (M2-07)

Live E2E tests execute Playwright journeys `J0–J4` (plus extended journeys when configured) against a live Macy instance:

- **Nightly CI:** `.github/workflows/e2e-live.yml` runs at `03:00 UTC` when repository variable `LIVE_E2E_ENABLED=true`, or manually via `workflow_dispatch`.
- **Auth:** Provide a Studio session (Playwright storage state JSON) in secret `PLAYWRIGHT_STORAGE_STATE`.
- **Budget & diagnostics:** `BudgetGuard` aborts on cap overrun; each journey retries once (`--reruns 1`) and saves failure traces/screenshots to `artifacts/playwright-results/`.
- **Run locally:**

  ```sh
  uv run playwright install chromium
  STAGING_APP_URL=http://localhost:8000 uv run pytest tests/test_live_e2e_j0_j4.py -m live_e2e --tracing retain-on-failure --screenshot only-on-failure
  ```

## Monitoring and failure alerts (`M5-01`, `ADR-023`, `F20 AC5–AC6`)

- **Sentry (`SENTRY_DSN`):** Studio API, CLI, and worker initialize Sentry automatically when `SENTRY_DSN` is set, tagging events with `workspace_id`, `run_id`, the CLI `command`, and release (`APP_TAG` or package version) while scrubbing DSN passwords, `Bearer` tokens, query secrets, secret prefixes, and sensitive keys. Reports hold no local variables, request bodies, command line or outgoing requests. Verify delivery after deploy:

  ```sh
  dc_prod exec studio macy test-sentry
  ```

- **Weekly pipeline heartbeat (`HEARTBEAT_URL`):** `execute_run` sends `GET $HEARTBEAT_URL` on completion and `GET ${HEARTBEAT_URL%/}/fail` on failure or `blocked(integration_missing)` (HTTPS required in production).
- **Backup heartbeat and alerts (`BACKUP_HEARTBEAT_URL`, `BACKUP_ALERT_URL`):** `scripts/backup.sh` pings `GET $BACKUP_HEARTBEAT_URL` on success and, on any error, deletes `.last_backup_ok`, pings `GET ${BACKUP_HEARTBEAT_URL%/}/fail`, and POSTs a JSON error payload to `BACKUP_ALERT_URL`.

## Known limitations (tracked)

- **Scheduled cron daemon not bundled in `worker`:** `worker` (`python -m engine --worker`) processes queued Studio `Run now` runs and webhook deliveries; automatic `schedule_cron` and nightly `purge` require host cron or external Supercronic until a dedicated scheduler service is added.
- **Migration-default `readonly` password:** The `readonly` database role keeps its migration password until external BI reporting is enabled (port `5432` stays closed outside the Compose network).
- **Live VPS & pilot pending:** Live VPS rollout (`v0.1.0` + `PROD_DEPLOY_ENABLED=true`) and the 4-week editorial pilot (`M5-02`) remain to be executed with real host, OAuth, and vendor credentials.

## Pocket Runtime & Zero-DB Path B (`M7`, `ADR-029`–`ADR-031`)

### Path A — Pocket Single-Container Runtime (`infra/compose.pocket.yaml`)

1. Start the zero-`.env` stack (Studio + Embedded Worker + Postgres, plus optional `ollama` profile):

   ```sh
   docker compose -f infra/compose.pocket.yaml up -d
   # Optional local LLM profile:
   docker compose -f infra/compose.pocket.yaml --profile local-llm up -d
   ```

2. Open `http://localhost:8000` (set `MACY_PORT` for another host port). On an empty database, the 3-step Onboarding Wizard creates the admin (password sign-in; Google sign-in also works when `GOOGLE_CLIENT_ID` is set), configures capabilities (`core-compliance`, `seo-audit`, `editorial-pipeline`, `route-monitors`), applies an integration stack preset (`pocket_free`, `local_ollama`, `pro_cloud`), and auto-seeds brand/source/sitemap metadata from a website URL.
3. For unattended provisioning, run:

   ```sh
   docker compose -f infra/compose.pocket.yaml exec macy \
     macy init --email admin@example.com --password '<12 or more characters>' \
     --slug my-ws --name "My Workspace" --preset pocket_free --non-interactive
   ```

### Rotate the key in Pocket mode

The key list is `APP_ENCRYPTION_KEY` in `/data/.macy_secrets.json`, in the `macy_data` volume. The first key encrypts, and each key decrypts. Only the `macy` service creates the file. Each `macy` command that uses the database and the `mcp` service read it, because `infra/compose.pocket.yaml` mounts the volume in both containers. A command that finds no key there exits with an error.

- **Team stack:** do the same steps with `infra/compose.team.yaml`, the service `studio` (volume `team_data`), and `restart studio worker mcp` in steps 2 and 5. The `worker` service also reads the key list from the file, and only when it starts (#327).
- **Key in the environment:** if you give the containers `APP_ENCRYPTION_KEY` yourself (override file), Macy uses that value. When Studio starts, it also writes that value over the one in the file, so a key that is only in the file is lost. Before you set or change the value, do step 1 to save the file. Put the key from the file in your list, after the new key (`"<new>,<key from the file>"`). Then do the steps in [Secrets and rotation](#secrets-and-rotation) with your override file. After each change of the value, create the containers again with `up -d`: `restart` does not apply it.

1. Show the file and save the key in your password manager:

   ```sh
   docker compose -f infra/compose.pocket.yaml exec macy cat /data/.macy_secrets.json
   ```

2. Add a new key in front of the old one, then restart Macy. The restart must come before step 3: from then on, Macy saves with the new key.

   ```sh
   docker compose -f infra/compose.pocket.yaml exec macy python -c "import json, pathlib; from cryptography.fernet import Fernet; p = pathlib.Path('/data/.macy_secrets.json'); s = json.loads(p.read_text()); s['APP_ENCRYPTION_KEY'] = Fernet.generate_key().decode() + ',' + s['APP_ENCRYPTION_KEY']; t = p.with_suffix('.tmp'); t.touch(0o600); t.write_text(json.dumps(s)); t.replace(p)"
   docker compose -f infra/compose.pocket.yaml restart macy
   ```

   Do step 1 again to save the new key too, then clear the terminal. If Macy does not start because the file is damaged, do [Restore the key file](#restore-the-key-file).

3. Rotate. The command reads the key list from the file:

   ```sh
   docker compose -f infra/compose.pocket.yaml exec macy macy rotate-key
   ```

4. If the command names a skipped secret, do step 3 of [Secrets and rotation](#secrets-and-rotation) with the list in the file. To add a key at the end of the list, show the file (step 1), add the key to the copy in an editor, and do steps 2 to 4 of [Restore the key file](#restore-the-key-file) with your edited copy as it is. Do step 3 again. Do the same for a key that you already removed.
5. When the rotation is complete (step 4 of [Secrets and rotation](#secrets-and-rotation)), remove the earlier keys from the file and restart Macy. If you did step 2 again after the last rotation, do step 3 again first. Delete each `.macy_secrets.damaged-…` file too.

   ```sh
   docker compose -f infra/compose.pocket.yaml exec macy python -c "import json, pathlib; p = pathlib.Path('/data/.macy_secrets.json'); s = json.loads(p.read_text()); s['APP_ENCRYPTION_KEY'] = s['APP_ENCRYPTION_KEY'].split(',')[0]; t = p.with_suffix('.tmp'); t.touch(0o600); t.write_text(json.dumps(s)); t.replace(p)"
   docker compose -f infra/compose.pocket.yaml restart macy
   ```

   Keep the earlier key in your password manager as long as you have a copy of the database from before step 3.

If you use the `mcp` profile, restart that service after steps 2 and 5: `docker compose -f infra/compose.pocket.yaml --profile mcp restart mcp`.

#### Restore the key file

Macy stops with `Cannot read the key file` when the file is damaged, not readable, or holds no key. It does not change the file. Do not delete the file: it can hold the only copy of a key.

For the Team stack, use `infra/compose.team.yaml` and `studio` instead of `infra/compose.pocket.yaml` and `macy` in steps 1 to 3. Use `stop studio worker mcp` in step 2 and `restart studio worker mcp` in step 4.

1. Show the file. It holds secrets, so do this where nobody else can read the screen:

   ```sh
   docker compose -f infra/compose.pocket.yaml run --rm --no-deps --user root macy cat /data/.macy_secrets.json
   ```

2. Stop Macy, because it creates a new key when it starts without a file. Then move the file aside:

   ```sh
   docker compose -f infra/compose.pocket.yaml stop macy
   docker compose -f infra/compose.pocket.yaml run --rm --no-deps macy sh -c 'mv /data/.macy_secrets.json /data/.macy_secrets.damaged-$(date +%s)'
   ```

3. Put a good file in its place, or continue without one:

   - **You set `APP_ENCRYPTION_KEY` yourself:** continue with step 4. Studio writes your key into a new file. Stored secrets open when your list has every key in use. If step 1 shows a key that your list does not have, add it after your keys first.
   - **Step 1 shows a key, or you have a copy:** write the full content of the file, in the format of your copy: `{"APP_ENCRYPTION_KEY": "<key>"}`. If step 1 and the copy have different keys, use both with a comma between them, the key from step 1 first. Use a key only when it is whole: 44 characters, with `=` at the end. Run this command, paste the content, press Enter and then Ctrl-D:

     ```sh
     docker compose -f infra/compose.pocket.yaml run --rm --no-deps macy sh -c 'umask 077; cat > /data/.macy_secrets.json'
     ```

   - **There is no key in the file, in your password manager or in `.env`:** continue with step 4. Studio creates a new key. Stored secrets do not open with a new key, so enter each secret again: step 3 of [Secrets and rotation](#secrets-and-rotation). After an interrupted first start, nothing is stored yet and there is nothing to enter.

4. Restart Macy: `docker compose -f infra/compose.pocket.yaml restart macy`. If you changed your own `APP_ENCRYPTION_KEY`, use `up -d` instead: `restart` does not apply it. If you use the `mcp` profile, restart that service too.
5. In Studio, test a connected app that has a stored secret. When it works, save the new file in your password manager and delete the `.macy_secrets.damaged-…` file, because it can hold a key.

### Path B — Zero-Docker Stateless CLI & MCP

Install lightweight core extras (`uvx --from "macy[core]" macy ...` or local `.venv`) and run without `DATABASE_URL` or Docker:

```sh
macy audit https://example.com --stateless --json
macy import-draft --file ./draft.md --format blog-short --stateless --json
macy mcp --transport stdio --stateless --check
```

## Private Context Overlay & Clean OSS Release (`M8`, `ADR-032`, `F23`)

### Running `macy` with Private Context (`./context/`)

1. Keep proprietary industry packs (`packs/industries/<slug>/`), brand fixtures (`fixtures/seed_*.yaml`), private `.env.*` files, and founder docs inside git-ignored `./context/` (or set `MACY_CONTEXT_DIR` / `MACY_PACKS_DIR` / `MACY_FIXTURES_DIR`).
2. **Docker Pocket (`infra/compose.pocket.yaml`):** automatically bind-mounts `${MACY_HOST_CONTEXT_DIR:-../context}` read-only to `/data/context` (`MACY_CONTEXT_DIR=/data/context`).
3. **Standard Compose stack:** compose with `infra/compose.context.example.yaml` (or `context/compose.private.yaml`):

   ```sh
   docker compose -f infra/compose.yaml -f infra/compose.context.example.yaml up -d
   ```

4. Workspaces also snapshot resolved industry pack definitions in `workspaces.config["industry_pack_snapshot"]`, so runtime evaluation continues cleanly even if overlay files are later unmounted.

### Building & Verifying the Clean Orphan `macy` Release

1. Run the full verification & OSS hygiene suite (`sh scripts/check.sh`).
2. Build a single clean orphan commit on `oss-main` from the verified tree (`HEAD^{tree}`):

   ```sh
   TREE_COMMIT=$(git commit-tree HEAD^{tree} -m "feat: initial open-macy v0.2.0 open-source release (Apache-2.0)")
   git branch -f oss-main "$TREE_COMMIT"
   uv run python scripts/check_oss_hygiene.py --check-git-history --branch oss-main
   ```

3. Push `oss-main` to the public repository (maintaining app/CLI name `macy`):

   ```sh
   git remote add open-macy https://github.com/LesserWords/Macy.git
   git push open-macy oss-main:main
   ```

4. Validate `macy` locally and in Pocket/Docker against `./context/` before swapping GitHub repository names, retaining the current private repo (`private-context-v0.2` / `dev`) as the full-history & private context backup.

### Upgrading Pre-M9 Crontabs, MCP Clients & Compose Defaults (`M9`, `ADR-033`)

`M9` standardized the Python package (`macy`), CLI binary (`macy`), plugin entry-point groups (`macy.*`), and default Compose `APP_IMAGE` (`macy`) as a clean break without backwards-compatibility aliases. When upgrading an existing pre-M9 host:

1. Regenerate host crontabs via `macy crontab --workspace <slug>` so scheduled commands invoke `macy run-week` and `macy purge`.
2. Update local/remote AI client MCP configs (Antigravity, Claude Desktop, Claude Code, Cursor) to invoke `macy mcp`.
3. Pin `APP_IMAGE` explicitly in existing VPS `.env` files if pulling a historical pre-M9 container image tag.

### Upgrading: runs read only the workspace's pack (#291)

A run now reads the workspace's own sources and the shared sources of its industry pack. Before, it read the shared sources of every pack.

1. In each workspace, open **Settings → Trusted Sources** and check that at least one shared source of its pack is on.
2. Only if a pack has no shared source yet, run `macy seed-sources --pack <pack>`.

Seeding a pack again resets its shared sources to the pack file.

A run with no source writes a warning in the `worker` log (Pocket: `macy`).

### Upgrading: one shared source per pack and domain (#316)

The migration `20261223000001_sources_domain_per_pack.sql` keeps all rows. Before it, two packs that list the same domain shared one row, and the last seeded pack owned it.

1. Deploy as usual. The `migrate` service applies the migration before the engine services start.
2. Write down the shared sources that are switched off. A new seed switches them on again.
3. In each workspace, open **Settings → Trusted Sources**. If a domain of its pack is missing, run `macy seed-sources --pack <pack>`. Only that pack needs it.

Seeding resets the name, address, topics, and on or off state of the pack's shared sources.

After a rollback to an image from before this release, `macy seed-sources` fails until you upgrade again. Runs and Settings work as before.

## Troubleshooting

| Symptom | Cause | Fix |
|---|---|---|
| `deploy:` preflight exits before any container change | `.env` is missing, not mode `600`, or still has `CHANGE_ME` | Fix `.env`, run `chmod 600 .env`, and deploy again |
| Smoke check fails on `/healthz` and the deploy rolls back | `studio` did not start, or Caddy cannot reach it | Run `dc logs --tail=200 studio caddy`, fix the cause, and redeploy |
| `worker`, `mcp`, or `caddy` stays in `Created` | `studio` is not healthy yet (it runs migrations first) | Run `dc logs studio`; fix the failed migration or database password |
| **Continue with Google** is missing in Studio | `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, or a public origin (`MCP_PUBLIC_URL` / `DOMAIN`) is not set | Set all three in `.env` and restart `studio` |
| Google returns `redirect_uri_mismatch` | The OAuth client does not list `<origin>/api/v1/auth/google/callback` | Add that exact URI in Google Cloud Console |
| Pocket Studio does not open on `http://localhost:8000` | Another program uses port `8000` | Set `MACY_PORT=<free-port>` and run `docker compose -f infra/compose.pocket.yaml up -d` again |
