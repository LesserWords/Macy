# Developer & CLI Guide

Use this guide to run Macy locally, use the `macy` CLI, pass the quality gates, and extend Macy (plugins, packs, prompts, translations, and migrations).

> **Reference:** [ADR-036](../adr/ADR-036-marketing-studio-react-fastapi.md) · [ADR-040](../adr/ADR-040-unified-identity-and-oauth-authorization-server.md) · [ADR-041](../adr/ADR-041-studio-serving-topology.md) · [Plan M16](../plans/M16.md) · [User Guide](user-guide.md)

> **Related docs:**
> - Product & workflow overview → [README.md](../../README.md) · [User & Editorial Guide](user-guide.md) · [Theme Pool & Research Depth Visual Guide](theme-pool-and-research-depth.md)
> - AI client & HTTP MCP setup → [MCP Guide](../MCP.md)
> - Env variables & external API keys → [Environment Variables & External Credentials Guide](environment-and-credentials.md)
> - Database schema & design invariants → [DATA-MODEL.md](../architecture/DATA-MODEL.md)
> - VPS operations, backups, and retention → [Operations Runbook](../runbook.md)
> - Architecture decisions & OpenSpec workflow → [ADRs](../adr/README.md) · [Delivery Plan](../plans/README.md)

---

## Quick Summary

- **One browser surface:** Macy Studio (`engine/api` FastAPI + `web/` React) serves at `/` on port `8000`. `/healthz` reports health.
- **One sign-in service:** Studio checks email and password (PBKDF2) or Google, and keeps sessions in the database (`ADR-040`).
- **Recommended path:** Run `sh scripts/check.sh` and `npm --prefix web test` before every PR; point tests only at a `*_test` database.

---

## 1. Architecture Boundaries

Macy is structured as a modular monolith enforced by `import-linter` (`pyproject.toml`):

```text
web/ (Studio SPA) ─► engine/api/ (FastAPI) ──┐
engine/cli.py (CLI)   ──┼──► engine/services.py (membership checks, transactions, audit events)
engine/mcp/ (MCP)     ──┤          │
                        │          ▼
                        │    domain modules: research · strategy · seo · audit · crawl · monitors · production · quality · pipeline · scheduler · budget · webhooks
                        │          │  (depend on engine/contracts.py + ports.py, never vendor adapters)
                        │          ▼
                        └──► engine/db.py (all SQL, every query scoped by workspace_id)
```

Key architectural rules:
- **No SQL outside `engine/db.py`** and every tenant query requires `workspace_id` (`tests/test_tenant_scoping.py` parses every SQL query in `engine/db.py`).
- **Studio API, CLI & MCP import `engine.services` and `engine.contracts` only** (`lint-imports` rejects `engine.db` imports in `engine.cli` and `engine.mcp`).
- **Contracts (`engine/contracts.py`):** Typed Pydantic v2 models (`ResearchRecord`, `Opportunity`, `EditorialBrief`, `ContentDraft`, `QualityReport`, `PublishRequest`, `PublishedContent`, `BrandProfile`, `CampaignConfig`, `KeywordData`, `AuditCheckResult`, `CategoryScore`, `CrawlConfig`, `PageAuditReport`, `SiteAuditReport`), each carrying `schema_version` where persisted.
- **Outbound HTTP (`engine/safe_http.py`):** All user-configured URLs (feeds, webhooks, `http_webhook` publisher) go through SSRF validation (DNS resolution check refusing private/loopback/link-local/metadata IPs, 10 s timeout, 1 MB cap, no cross-host redirects, HTTPS required in production).

---

## 2. Environment, Sign-In & Compose Overlays

| File | Purpose |
|---|---|
| `infra/compose.yaml` | Base stack: `db` (`postgres:18-alpine`), `migrate` (`dbmate`), `studio` (`uvicorn engine.api.app:create_api_app --factory` on `:8000`), `worker` (`python -m engine --worker`), opt-in `mcp` (`profiles: ["mcp"]` on `:8765`) |
| `infra/compose.pocket.yaml` | Single-app Pocket stack: `db` + `macy` (Studio on `:8000`, `POCKET_MODE=true`, `AUTO_MIGRATE=true`, `EMBEDDED_WORKER=true`, persistent `macy_data` `/data`, zero `.env`), plus optional `--profile mcp` and `--profile local-llm` (`ollama`) |
| `infra/compose.override.yaml` | Local dev overlay: exposes `5432`, `8000`, and `127.0.0.1:8765` (for `--profile mcp`), sets `APP_ENV=development`, bind-mounts `engine/` |
| `infra/compose.e2e.yaml` | CI/local offline E2E: sets `APP_ENV=test`, exposes test DB/MCP (`55432`/`8765`), adds `webhook-receiver` (`:9000`) and `fake-oidc` (`:8080`) |
| `infra/compose.test-db.yaml` | Only for `scripts/test-db.sh`: turns off the disk syncs of the throwaway test database |
| `infra/compose.prod.yaml` | Staging/prod overlay: adds `caddy` (`80`/`443`; `/mcp*` → `mcp:8765`, everything else → `studio:8000`) + `backup` (`pg_dump` → `/offsite`), requires `.env` secrets (`${VAR:?}`), zero raw host ports on DB/UI/MCP |

### Sign-In (`engine/api/routes_auth.py`, `engine/passwords.py`, `ADR-040`)
- **Email and password:** Studio checks `users.password_hash` (`pbkdf2_sha256$600000$...`). Macy blocks sign-in after 5 failed attempts in 15 minutes (`RateLimitExceededError`).
- **Google:** Set `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET`. Studio shows **Continue with Google** and uses the callback `<origin>/api/v1/auth/google/callback`.
- **Sessions:** Studio stores a hashed session token in `user_sessions` and checks a CSRF token on every write.
- **MCP test identity:** `MACY_TEST_USER_EMAIL` works only for local MCP in `development` or `test`. Macy refuses it in `staging` and `production` (`FakeIdentityForbiddenError`).

### Running & Testing Live Locally
- **Rebuild after image changes:** After `Dockerfile`, `pyproject.toml`, or `fixtures/` changes, run `docker compose up -d --build` so running `studio` and `worker` containers pick up the updated image. After `web/` changes, run `npm --prefix web run build` (the image builds the SPA itself).
- **Dev vs Prod adapter parity:** In `compose.override.yaml` (`APP_ENV=development`), configuring apps in **Connected Apps** (OpenRouter, Brave, DataForSEO, Publisher) executes real vendor API calls, while unconfigured ports still fall back to `Fake*` adapters. To enforce `staging`/`production` parity (`RSSFeedSource`/`TrafilaturaExtractor` defaults + `blocked(integration_missing)` if `llm`/`news_search` is absent + Caddy TLS/Google OIDC), run the `compose.prod.yaml` overlay locally (`SKIP_PULL=1 SMOKE_INSECURE=1 sh scripts/deploy.sh`, see [Operations Runbook](../runbook.md#two-projects-on-one-host)).
- **Worker vs Scheduled Cron:** `worker` (`python -m engine`) polls queued Studio `Run now` jobs and outbound webhooks every `WORKER_POLL_INTERVAL_SECONDS` (default `15 s`), whereas automatic `schedule_cron` execution and nightly `02:00 UTC` `purge` require wiring external/host cron or Supercronic from `macy crontab`.

---

## 3. Complete CLI Reference (`macy`)

Invoke via `docker compose exec studio macy <command>` (Pocket: `exec macy macy <command>`) or locally via `uv run macy <command>` (equivalent to `python -m engine.cli`).

### Workspace, Brand & Source Bootstrap

| Command | Arguments & Flags | Description |
|---|---|---|
| `init` | `[--email] [--password] [--slug] [--name] [--capabilities] [--preset] [--site-url] [--non-interactive] [--json]` | One-command first-boot provisioning: creates owner, workspace, capabilities, preset (`pocket_free`/`local_ollama`/`pro_cloud`), and optional URL auto-seed. |
| `create-workspace` | `<slug> --name <name> [--pack general] [--timezone America/Sao_Paulo]` | Validates slug/pack/IANA timezone and provisions a `workspaces` row. |
| `add-owner` | `<workspace> <email>` | Creates/fetches user by email, assigns `owner` membership, emits `membership.created`. *(Workspace slug must already exist via `create-workspace`.)* |
| `seed-brand` | `<workspace> [--fixture <path>]` | Seeds `BrandProfile` from YAML (defaults to `fixtures/seed_example.yaml`; see [Brand Fixtures Guide](brand-fixtures-guide.md)). Requires an existing workspace owner. |
| `seed-sources` | `[--pack <slug>]` | Loads shared sources (`workspace_id IS NULL`) from `packs/industries/<pack>/sources.yaml` (default: `general`). Resets the shared rows of that pack to the pack values; the on/off choice of each workspace stays. It does not change a shared row whose domain is not in the pack file ([runbook](../runbook.md#reset-shared-sources)). |
| `verify-sources` | `[--pack <slug>] [--days 30] [--offline]` | Probes all pack sources over the lookback window and prints `records_found`, `dated_pct`, and status (`ok` / `disabled` / `no_records` / `error`). |
| `import-sitemap` | `<url> [--workspace <slug-or-id>] [--fetch-titles]` | Idempotently imports existing blog URLs from a sitemap XML/index (or a local file, outside production only) into `publications` (`mode='live'`) so reports flag already-covered topics. Studio: **Settings › Published posts** (admin). |
| `import-draft` | `--file <path.md\|.pdf> [--workspace <slug-or-id>] [--format blog\|blog-short\|blog-long] [--brief-id <uuid>] [--topic <str>] [--primary-keyword <str>] [--deterministic-only] [--stateless] [--json]` | Parses Markdown/frontmatter or PDF into a `ContentDraft` and runs compliance evaluation (`--stateless` runs zero-DB Path B check + JSON-LD generation). Studio: **Drafts › Import draft** (`POST /api/v1/drafts/import`). |
| `adapt-draft` | `--file <path.md\|.pdf> [--markdown <text>] [--workspace <slug-or-id>] [--brand-fixture <path>] [--industry-pack <slug>] [--format blog\|blog-short\|blog-long] [--max-similarity 0.65] [--deterministic-only] [--offline] [--stateless] [--output <out.md>] [--json]` | Adapts a draft by value to a target brand/persona with `check_adaptation_uniqueness` (`max_similarity <= 0.65`), staging at Gate 2 in DB mode or running zero-DB in `--stateless` mode (`ADR-034`). `--stateless` needs `--offline`: a priced LLM needs a workspace for spend caps (`ADR-016`). Studio: **Import draft** with **Adapt** (`adapt: true`). DB mode refuses at the campaign monthly cap before the rewrite. |
| `audit` | `<url> [--crawl] [--max-pages <n>] [--plan free\|paid] [--stateless] [--json]` | Runs a 7-category single-URL SEO+GEO audit or a bounded BFS site crawl (`free` `20`, `paid` `50`, hard cap `200`; `--stateless` runs with zero DB). |

### Pipeline Runs, Scheduling & Webhooks

| Command | Arguments & Flags | Description |
|---|---|---|
| `run-week` | `[<workspace> \| --workspace <slug-or-id>] [--campaign <name-or-id>] [--user-id <uuid>] [--offline] [--window-days 7] [--themes <5..30>] [--depth shallow\|standard\|deep]` | Triggers a run, executes bounded discovery + scoring synchronously, and compiles the weekly report (defaulting `--themes`/`--depth` to campaign settings; per-run overrides snapshot without mutating saved settings). In live/production mode (`offline=False` or `APP_ENV=staging\|production`), missing `llm`/`news_search` integrations block cleanly (`blocked_reason='integration_missing'`). |
| `run-now` | `<workspace> [--campaign <name-or-id>] [--user-id <uuid>] [--offline]` | Queues a manual run (`run_now`) for the background worker loop (`python -m engine --worker` / `KEEP_ALIVE=true`). Passing `--offline` executes the queued run immediately with fake adapters. |
| `run-stage` | `<run-or-record-uuid> [--stage <stage>] [--offline]` | Re-runs failed items for a `research_record` UUID or resumes/re-runs a `blocked`/`failed` run stage (`research`, `score`) cleanly with configured live adapters (pass `--offline` to force fakes). |
| `brief` | `--workspace <slug-or-id> --topic-id <uuid> [--format-slug blog] [--funnel-stage tofu\|mofu\|bofu] [--depth shallow\|standard\|deep] [--force] [--offline] [--json]` | Generates or loads the editorial brief for an approved topic (`--depth` overrides the research depth for this brief without changing the campaign default; `--force` writes a new version even when the stored brief fits). |
| `crontab` | `[--workspace <slug-or-id>]` | Generates a Supercronic crontab emitting `CRON_TZ=<workspace-tz> <schedule_cron> macy run-week --workspace ...` plus daily `02:00 UTC` `macy purge`. |
| `webhooks-deliver` | `[--batch-size 10]` | Dispatches due `pending` / retrying `webhook_deliveries` rows using Standard Webhooks HMAC-SHA256 signing and `safe_http`. |

### Integrations, Encryption & Observability

| Command | Arguments & Flags | Description |
|---|---|---|
| `plugins list` | — | Lists all discovered entry-point plugins across the 8 ports (including the optional `llm_local`). |
| `capabilities` | `{list,enable,disable} <slug> [--workspace-id \| --workspace] [--user-id]` | Lists or toggles workspace capability plugins (`core-compliance`, `seo-audit`, `editorial-pipeline`, `route-monitors`). |
| `integrations set` | `--workspace-id <uuid> --port <port> --plugin <name> --user-id <uuid> [--settings '<json>'] [--secrets '<json>']` | Configures a workspace integration programmatically and encrypts secrets via Fernet. Every port goes through `services.save_integration`, like the REST route: only an admin may set it, and URLs get the same checks (#209). `--port llm_local` also needs `ollama` or `openai_compat` and a local base URL (`ADR-047`). |
| `integrations preset` | `{list,apply} [<preset_name>] [--workspace-id <uuid>] [--user-id <uuid>] [--json]` | Lists or atomically applies `pocket_free`, `local_ollama`, or `pro_cloud` stack presets. |
| `rotate-key` | `[--workspace-id <uuid>]` | Re-encrypts `workspace_integrations.secrets` and `webhook_subscriptions.secret` using `MultiFernet`. It takes the keys from the configured list (`APP_ENCRYPTION_KEY`, or `.macy_secrets.json` in Pocket mode) and encrypts with the first one; that list must have the new key and the old key. Exits with an error when values are stored and none needed an earlier key, and names each secret (workspace and port, or webhook id) that no current key opens. |
| `encrypt-credentials` | `[--check]` | Moves plugin credentials from `workspace_integrations.settings` to the encrypted `secrets`. Prints workspace, port, plugin and field names, never a value. `--check` only lists. Exit code 1 when a row fails, or when `--check` finds one. In Pocket mode it reads the stored key and never creates one. If `rotate-key` runs at the same time, both need the same key list. |
| `test-sentry` | — | Sends and flushes a synthetic test exception via `SENTRY_DSN` to verify Sentry connectivity and scrubbing (`F20 AC5`). |
| `mcp` | `[--transport stdio\|streamable-http] [--host 127.0.0.1] [--port 8765] [--mock] [--allow-owner-fallback] [--stateless] [--check]` | Starts the Macy MCP server (see [MCP Guide](../MCP.md)). `--stateless` runs zero-DB Path B `stdio` mode. `--mock` and `--allow-owner-fallback` are forbidden in `staging`/`production`/`prod`. `--check` validates config without starting a listener. |

### Data Retention & LGPD Privacy (`ADR-024`)

| Command | Arguments & Flags | Description |
|---|---|---|
| `correct-ingested-documents` | `[--workspace-id <uuid>] [--apply]` | One-time correction: marks documents that an ingest before #296 wrote last as `not_fetched` and `unverified`, and removes a date that is only the ingest time. Lists the documents; `--apply` changes them. See the [runbook](../runbook.md). |
| `dedupe-documents` | `[--workspace-id <uuid>] [--apply]` | One-time clean-up: merges documents that an older ingest stored under a non-canonical address. Lists the copies; `--apply` merges them and deletes the others. See the [runbook](../runbook.md). |
| `purge` | `[--now <iso-utc>] [--workspace-id <uuid>]` | Enforces retention under the least-privilege `retention` role (`RETENTION_DATABASE_URL` / `DATABASE_URL`): deletes `llm_payloads` > 90d, nulls `documents.extracted_text` > 365d, deletes `delivered`/`dead` `webhook_deliveries` > 30d, deletes `events` > 24mo, deletes `ai_proposals` > 90d. |
| `anonymise-user` | `<email>` | LGPD user deletion: replaces email with `deleted-<user_id>@anonymised.invalid`, clears `name`, deletes `memberships`, scrubs PII keys from `events.payload` while keeping opaque `actor_user_id`, and clears the `note` of the user's `ai_proposals`. |

---

## 4. Quality Gates & Testing

### Full Gate Runner (`scripts/check.sh`)
Run all CI quality gates locally before opening a PR:

```sh
sh scripts/check.sh
```

The script exits `2` before its first check in these cases:

- **`GIT_DIR` or `GIT_WORK_TREE` is set:** unset the variable and run it again.
- **`web/dist` is missing or older than the web sources:** run `npm --prefix web ci && npm --prefix web run build` (`scripts/check_web_build.sh`).

When the full run failed only in named tests, fix them and run the short way back:

```sh
sh scripts/check.sh --after-tests tests/test_x.py::test_y
```

It runs every step, but pytest runs only the named tests. The rules are in the [runbook](milestone-delivery-runbook.md#62-verification-and-troubleshooting-ci-failures).

`scripts/check.sh` enforces:
1. **Lint & Format:** `uv run ruff check .` and `uv run ruff format --check .` (includes McCabe `C901 ≤ 10`, Pylint complexity/branch/arg limits, Bandit `S` rules).
2. **Strict Typing:** `uv run mypy` (`strict = true` across `engine`, `evals`, `scripts`, `spikes`, `tests`).
3. **Cognitive Complexity:** `uv run complexipy engine --max-complexity-allowed 15`.
4. **Dead Code:** `uv run vulture` (against `vulture_whitelist.py`).
5. **Architecture Boundaries:** `uv run lint-imports` (no cycles in `engine`; `engine.cli` cannot import `engine.db`).
6. **Duplication:** `npx --yes jscpd@4.0.5 .`.
7. **Migration Safety:** `npx --yes squawk-cli --no-error-on-unmatched-pattern db/migrations/*.sql`.
8. **Unit, Contract & Offline E2E Tests:** `uv run pytest -n auto --dist worksteal` against `TEST_DATABASE_URL` (`H2-01`; default `addopts` excludes `-m 'eval'` and `-m 'live_e2e'`, requires `≥ 90%` branch coverage on `engine`).
9. **Diff Coverage:** `uv run diff-cover coverage.xml --fail-under=100` against `origin/dev` / `origin/main`.
10. **Hotspots & OpenSpec:** `scripts/hotspots.py` and `npx --yes @fission-ai/openspec@1.16.0 validate --all --strict --no-interactive`. Set `OPENSPEC_TELEMETRY=0` when you run `openspec` by hand.

### Security-Stub Guard (`H2-03`)

> **Reference:** `tests/security_stubs.py` · `tests/test_h2_03_security_stub_guard.py` · [H2 plan](../plans/H2.md#h2-03)

A test that patches an auth check (`require_member`, `require_role`, `_authorize`, `authenticate_local_user`, MCP or OAuth token verification) passes without that check. The guard parses every test module and fails when such a stub has no `ALLOWLIST` entry.

A stub is acceptable only when one of these is true:

1. It forces a low role (`viewer`) to reach a denial branch. It grants no access.
2. It is a unit test on a fake connection, and the role is covered by the `H1-02` contract test (`tests/test_h1_02_rbac_action_policy.py`).
3. The same test asserts the real denial first, and the stub only reaches a later error branch.

Add `"tests/<file>.py::<test>": "<reason>"` to `ALLOWLIST`. The guard also fails on a stale entry or a reason shorter than four words. Do not stub an auth check in a test that asserts access control; use a real member and role instead.

### Abuse-Case Harness (`H2-04`)

> **Reference:** `tests/contracts/harness.py` · `tests/contracts/test_abuse_cases.py` · [H2 plan](../plans/H2.md#h2-04) · [ADR-037](../adr/ADR-037-team-rbac-and-magic-invites.md)

The harness checks two abuse cases for every service:

1. **Tenant isolation:** a member of workspace A calls each workspace action with workspace B's ID. The service must raise `PermissionError` before any work.
2. **Identity proof:** an AST scan finds each public service that writes a password hash, token, invite, or OAuth grant. Each one needs a proof kind in `CREDENTIAL_WRITERS`.

To add a service:

- **Workspace action** (`workspace_id` and `user_id` or `actor_user_id`): add it to `ACTION_ROLES` (`H1-02`). The sweep finds it. If a required parameter needs a real value, add a dummy to `_DUMMIES`.
- **Credential writer:** add `"<service>": "<kind>"` to `CREDENTIAL_WRITERS`. Use `actor` (in `ACTION_ROLES`), `secret` (wrong token or password fails), `oauth-provider` (called only by `engine/mcp/oauth.py`), `session` (called only by `engine/api/consent.py`, which checks the Studio session and CSRF token), `sign-in` (called only by `engine/api/routes_auth.py`), `operator` (no caller in `engine/api/` or `engine/mcp/`), or `first-boot` (refuses once a workspace exists). A `secret` or `first-boot` writer also needs a probe in `test_abuse_cases.py`.
- Do not classify a writer to make the test pass. If no kind fits, the service needs an identity check first.

### Spec & ADR Traceability (`H2-05`)

> **Reference:** `scripts/check_traceability.py` · [H2 plan](../plans/H2.md#h2-05) · [ADR-038](../adr/ADR-038-remote-mcp-oauth21-and-user-tokens.md) · [ADR-039](../adr/ADR-039-turnkey-team-deployment.md)

`check.sh` and CI `check` run `uv run python scripts/check_traceability.py`. It runs four checks:

1. **Scenario → test:** in an OpenSpec change with one or more ticked tasks, each `#### Scenario` needs a line `- **Tests:** `tests/<file>.py::<test>``. A web test is `` `web/src/<file>.test.tsx::<test title>` ``; a web file without a title does not count, but it must exist. Each named test must exist.
2. **ADR claim → config:** a ```` ```macy-claims ```` YAML block in an ADR must match Compose. Keys: `containers.<tier>` (services without `profiles`) and `remote_mcp_default.<tier>`. Tiers: `pocket`, `team`. An unknown key or tier fails.
3. **MODIFIED header → main spec:** each `### Requirement:` under `## MODIFIED Requirements` in an open change must exist in `openspec/specs/<capability>/spec.md`. The failure names the change and the header. Archived changes are skipped.
4. **Markdown link → file:** each relative link in a tracked `.md` file must point to an existing file. The failure names the file and the line. URLs, anchors, absolute paths and code are skipped.

When you change a tier's services or default capabilities, update the claims block in the ADR in the same PR.

### Red-Commit Evidence & Security Review (`H2-06`, `ADR-043`)

> **Reference:** [ADR-043](../adr/ADR-043-red-commit-evidence.md) · [PR template](../../.github/pull_request_template.md) · [Milestone exit review](../plans/README.md#milestone-exit-review)

1. Commit the failing tests first, with the subject `test(red): <what> (#<issue>)`. Add a typed stub that returns a wrong but valid value if the tests import new code. A Python stub that raises is no red evidence. On the web side only a `TypeError`, `ReferenceError`, `SyntaxError`, load error or TypeScript error is rejected, so return a wrong value there too. Use `SKIP=mypy` only when the stub cannot be typed.
2. Commit the code that makes them pass in a separate commit. Do not squash the two commits before you push.
3. CI job `red-evidence` checks out each `test(red):` commit and runs the test files it changed. The job passes only when pytest reports failed tests (exit `1`). An import or collection error does not count. A test that fails on a raising stub or a missing module, name, table or route fails the job. Changed web tests run with `tsc --noEmit` and then Vitest; a TypeScript error, a load error, a `TypeError`, a `ReferenceError` or a `SyntaxError` fails the job (#244). The check reuses `web/node_modules`, or runs `npm ci` when it is missing.
4. A refactor with no behavior change adds the trailer `Red-Evidence: not-applicable (<reason>)` to one commit. A test-only synchronization or flake fix adds the same trailer. It changes tests only, makes no product change, and cannot fail on demand in a `test(red):` commit.

The `pre-push` hook runs this check on every `git push` (install it once per clone with `uv run pre-commit install`). Red tests that use the database need `TEST_DATABASE_URL`. You can also run the check by hand:

```sh
uv run python scripts/red_evidence.py --base origin/dev
```

When the PR touches auth, invites, tokens, OAuth, sessions, roles, or capabilities:

1. Fill the **Threat model / abuse cases** section of the PR template. Give each abuse case a test.
2. Run `/security-review` in Claude Code on the branch. Fix each finding, or list it in the PR with a reason.
3. Keep the wording at summary level. Report a vulnerability privately (`SECURITY.md`), not in the PR.

### Running Specific Test Suites

- **Fast offline suite (requires a migrated `macy_test` database, `H2-01`):**
  ```sh
  out="$(sh scripts/test-db.sh --port 45432)" && eval "$out" && uv run pytest -n auto --dist worksteal
  sh scripts/test-db.sh --port 45432 down
  ```
  1. Pick a free port from `1` to `65535`. The script refuses `5432`, the port of the dev database (`macy-db-1`).
  2. The script starts the Compose project `macy-test-<port>`, creates `macy_test`, and runs the migrations.
  3. It prints `export TEST_DATABASE_URL=...` with `127.0.0.1`. On some Windows hosts each `localhost` connection waits about 60 s.
  4. The first line stops if the script fails, so `pytest` never runs against an old URL.
  5. With `-n`, each worker gets a fresh copy of `macy_test` (`macy_gw0_test`, …). Set `PYTEST_XDIST_AUTO_NUM_WORKERS` to use fewer workers. Start one run at a time for each server, with no other client on `macy_test`.
  6. Run `down` to remove the project and its volume. Your dev stack stays as it is.
  <details>
  <summary>How the test database guard works</summary>

  ```mermaid
  flowchart LR
      Env{"TEST_DATABASE_URL"} -- "unset" --> Unset["URLs point to unset.invalid
(DB tests fail with a setup message)"]
      Env -- "name not *_test" --> Stop["pytest stops before collection"]
      Env -- "macy_test" --> Run["conftest exports DATABASE_URL,
OWNER_, RETENTION_, MIGRATION_DATABASE_URL"]
  ```

  1. Set only `TEST_DATABASE_URL`. `tests/conftest.py` derives the owner, retention, and migration URLs.
  2. Set `TEST_OWNER_DATABASE_URL` or `TEST_RETENTION_DATABASE_URL` only when your role credentials differ from the dev defaults.
  3. Never point tests at a database whose name does not end in `_test`. The suite refuses it.
  4. Read database URLs from `os.environ` in tests. Never hardcode a host or port (`tests/test_h2_01_test_db_isolation.py` fails).
  </details>
- **Studio tests and translation gate (same keys, no empty value in `pt-BR` and `en-US`):**
  ```sh
  npm --prefix web test -- --run
  ```
- **Offline E2E stack (`infra/compose.e2e.yaml`):**
  ```sh
  docker compose -p macy-e2e -f infra/compose.yaml -f infra/compose.e2e.yaml --profile mcp up -d --wait
  uv run pytest tests/e2e tests/test_journey_mcp_e2e.py
  docker compose -p macy-e2e -f infra/compose.yaml -f infra/compose.e2e.yaml --profile mcp down -v
  ```
  `infra/compose.yaml` sets `name: macy`. Always pass `-p <name>` for a throwaway stack. Without it, Compose replaces your dev containers (`macy-db-1`).
- **Live E2E Journeys J0–J8 (Playwright against a running Studio, budget-capped by `BudgetGuard`):**
  ```sh
  uv run playwright install chromium
  STAGING_APP_URL=http://localhost:8000 REQUIRE_LIVE_SERVER=true uv run pytest tests/test_live_e2e_j0_j4.py -m live_e2e --tracing retain-on-failure --screenshot only-on-failure
  ```
- **LLM Regression Evals (Cases 01–07 in `evals/cases/`, costs OpenRouter credits when `OPENROUTER_API_KEY` is set):** The live scoring, brief and writer evals also need `TEST_DATABASE_URL`. Their scoring and brief calls are recorded in `usage_ledger` on the `live-eval` test workspace (`ADR-016`). The writer, evaluate and rewrite calls are not recorded yet (follow-up to #171).
  ```sh
  uv run pytest evals/test_regression.py -m eval
  ```

---

## 5. Extending Macy

### Adding a New Integration Plugin (`ADR-005`, `ADR-008`, `ADR-028`)
1. Implement the matching `Protocol` in [engine/integrations/ports.py](../../engine/integrations/ports.py) (`LLMPort`, `FeedSourcePort`, `NewsSearchPort`, `ExtractorPort`, `KeywordProviderPort`, `PublisherPort`, `AnalyticsSourcePort`, `BrowserAuditPort`, `PageSpeedPort`, or `RankTrackerPort`).
2. Define a nested `class Settings(BaseModel)` with `model_config = ConfigDict(extra="forbid")`. Mark sensitive credentials as `SecretStr` so Studio renders password inputs and Macy encrypts them automatically. Macy does not save an app whose plugin has a credential-like field name (`api_key`, `token`, `auth` and others) or the format `password` with another text type. If a field with such a name holds no credential, list it in the class attribute `plain_settings`. Macy does not save a secret with a line break or another control character. If a secret has lines, such as a JSON file, list it in the class attribute `multiline_secrets`. List a key that the plugin sends in a request header in `header_secrets`: Macy then drops the spaces around it and refuses a character that HTTP refuses. Do not take a credential in a dictionary such as `headers`, or as a user name or a password in an address. Macy replaces the text of a validator with "refused by the plugin", because it can repeat the value. For another exception, the text is "the plugin stopped with `<type>`", and the log names the file and the line. If the text holds no value that was sent, raise `SettingRule` (`engine/integrations/credentials.py`), and Macy shows it. When you change an existing field to `SecretStr`, tell the operator to run `macy encrypt-credentials`.
3. Implement `healthcheck(self) -> None` (called by **Test** in Studio **Connected Apps**) and declare `SUPPORTED_LOCALES: tuple[str, ...]` (raising `UnsupportedLocale` if a requested locale cannot be served).
4. Register entry-point plugins under their `[project.entry-points."macy.<port>"]` group in [pyproject.toml](../../pyproject.toml) (e.g., `gsc = "engine.integrations.gsc:GSCAnalyticsSource"` under `macy.analytics_source`). *(Breaking change in `M9` / [ADR-033](../adr/ADR-033-macy-package-cli-and-tooling-identity.md): legacy pre-M9 plugin group names are no longer loaded.)*
5. Optional heavy extras in [pyproject.toml](../../pyproject.toml) (`uv sync --extra agent` for `scripts/compliance_agent.py`, `uv sync --extra audit-browser` for Playwright + `axe-core`) keep the default 4 GB VPS runtime lean.
6. Parametrize and pass the shared contract suite in [tests/test_contract_suites.py](../../tests/test_contract_suites.py). Zero edits to core pipeline modules are needed.

### Editing Config Packs & Prompts
- **Industry packs (`packs/industries/<slug>/`):** Loaded by `engine.config.load_industry_pack()` across the 3-layer overlay search path (`MACY_CONTEXT_DIR` → Pocket `/data/context` → built-in `packs/`). Built-in OSS packs include `general/` (default) and `b2b-saas/` (`profile.yaml`, `sources.yaml`, `audience.md`, `challenges.md`, `exclusions.md`, `terminology.md`). Place custom or proprietary packs and brand fixtures in git-ignored `./context/` without modifying tracked files.
- **Format packs (`packs/formats/<slug>/`):** Loaded by `engine.config.load_format_pack()`. Includes `blog/` (`800–2500` words), `blog-short/` (`400–800`), and `blog-long/` (`1800–3500`), each defining `format.yaml` and `rubric.yaml`.
- **Prompts (`prompts/*.md`):** `extract_research.md`, `score.md`, `brief.md`, `write_blog.md`, `rewrite_draft.md`, `evaluate.md`, `review.md`. Each prompt is SHA-256 hashed at load time so `usage_ledger` and `opportunities`/`briefs`/`drafts` track `prompt_version`.
- Whenever modifying `packs/` or `prompts/`, run the regression suite (`pytest -m eval`) and inspect `evals/cases/case_01.yaml`–`case_07.yaml`.

### Updating Studio Translations (`F19`, `ADR-036`)
1. Add each new key to `web/src/locales/pt-BR.json` and `web/src/locales/en-US.json`.
2. Use the key with `t("...")` from `react-i18next`. Do not put user-visible text directly in a component.
3. Run `npm --prefix web test -- --run`. `web/src/__tests__/i18n.test.ts` fails when a key is missing or empty.

### Changing Studio Colours, Type, or Spacing (`ADR-044`)
1. Edit the tokens in [`web/DESIGN.md`](../../web/DESIGN.md). Do not edit `web/src/design-tokens.css`: the CLI writes it.
2. Run `npm --prefix web run tokens`. The open `@google/design.md` CLI lints the file and writes the CSS.
3. Do not name a spacing token `xs`, `sm`, `md`, `lg`, or `xl`: Tailwind v4 would use it for `max-w-sm` and similar classes.
4. Run `uv run pytest tests/test_m17_01_design_tokens.py`. It fails when the CSS and `DESIGN.md` differ or a page loads a font from a CDN.

### Adding Database Migrations (`ADR-010`, `ADR-011`)
1. Create a forward/backward migration file in `db/migrations/` (using `dbmate` `-- migrate:up` / `-- migrate:down`).
2. Preserve multi-workspace invariants: `workspace_id NOT NULL`, composite foreign keys `(workspace_id, id)`, exact `numeric(12,6)` for money, guarded status transitions, and non-blocking DDL.
3. Verify with `npx --yes squawk-cli db/migrations/*.sql`, update committed `db/schema.sql`, and cover constraints in `tests/test_schema_constraints.py` and tenant filters in `tests/test_tenant_scoping.py`.

---

## 6. Troubleshooting

| Symptom | Cause | Fix |
|---|---|---|
| `pytest` stops before collection with a `_test` message | `TEST_DATABASE_URL` names a database that does not end in `_test` | Point `TEST_DATABASE_URL` at a throwaway `macy_test` database |
| `http://localhost:8000/` returns `404` (API and `/healthz` work) | The SPA build (`web/dist`) is missing | Run `npm --prefix web ci && npm --prefix web run build`, or rebuild the image |
| `403` on a Studio write from your own script | The request has no `X-CSRF-Token` header that matches the `macy_csrf` cookie | Read the cookie after sign-in and send it in the header |
| `lint-imports` fails after a new import | A surface imports `engine.db`, or a module cycle appeared | Call the service in `engine/services.py` instead |
| `npm --prefix web test` fails in `i18n.test.ts` | A key is missing or empty in one locale file | Add the key to both `pt-BR.json` and `en-US.json` |
