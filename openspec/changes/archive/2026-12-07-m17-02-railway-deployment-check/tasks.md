# Tasks — `M17-02` Railway with one Caddy origin

## Vertical Slices (`Red → Green → Refactor`)

- [x] **1. OpenSpec Proposal, ADR-045, and issue #100**
  - **Verify:** `npx --yes @fission-ai/openspec@1.16.0 validate --all --strict --no-interactive`.

- [x] **2. Slice 1 — Railway service files**
  - **Red:** write failing `tests/test_m17_02_railway_config.py` tests for the service files, the Caddy routes, and no secrets or new dependencies.
  - **Green:** `railway.toml`, `infra/railway/{caddy,mcp,worker,backup}.toml`, `infra/railway/Caddyfile`, `infra/railway/Caddy.Dockerfile`, `infra/railway/Backup.Dockerfile`.
  - **Verify:** `uv run pytest tests/test_m17_02_railway_config.py`.

- [x] **3. Slice 2 — Role passwords at migration time**
  - **Red:** write a failing test that `set_role_passwords` changes only the roles whose password is set.
  - **Green:** `engine/migrations.py`.
  - **Verify:** `uv run pytest tests/test_m17_02_railway_config.py`.

- [x] **4. Slice 3 — S3 backup upload**
  - **Red:** write failing tests that `backup.sh` uploads to `BACKUP_S3_URI` and exits non-zero when the upload fails.
  - **Green:** `scripts/backup.sh`.
  - **Verify:** `uv run pytest tests/test_m17_02_railway_config.py`.

- [x] **5. Slice 4 — `--check-oauth` smoke**
  - **Red:** write failing tests for health, RFC 9728 metadata, `401` with `WWW-Authenticate`, and HSTS.
  - **Green:** `scripts/post_deploy_smoke.py`.
  - **Verify:** `uv run pytest tests/test_m17_02_railway_config.py tests/test_post_deploy_smoke.py`.

- [x] **6. Docs & Universal Quality Gate**
  - Update `docs/runbook.md` (Option C), `docs/plans/M17.md`, `docs/plans/ROADMAP.md`, `docs/plans/README.md`, `docs/adr/README.md`, `ADR-041`, and `OWNER-TODO.local.md` (not committed).
  - **Verify:** `sh scripts/check.sh`.
