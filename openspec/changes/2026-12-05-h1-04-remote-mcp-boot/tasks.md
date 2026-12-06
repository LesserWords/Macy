# Tasks — `H1-04`

## Vertical Slices (`Red → Green → Refactor`)

- [x] **1. OpenSpec Proposal & Validation**
  - Propose `2026-12-05-h1-04-remote-mcp-boot` (`mcp-server`, `operations` deltas) and run `openspec validate --all --strict --no-interactive`.

- [x] **2. Slice 1 — Issuer**
  - **Red:** `tests/test_h1_04_remote_mcp_boot.py::test_issuer_comes_from_public_https_origin`, `test_plain_http_public_url_stops_startup`, `test_mcp_app_without_issuer_uses_tokens_only`.
  - **Green:** `engine/mcp/oauth.py::resolve_issuer`.

- [x] **3. Slice 2 — Authorization server in Studio**
  - **Red:** `test_studio_api_is_the_authorization_server`, `test_studio_api_without_issuer_serves_no_oauth`, `test_studio_spa_is_served_under_studio_path`, `test_mcp_app_is_resource_server_only`.
  - **Green:** `build_authorization_server_routes` in `create_api_app`; `build_protected_resource_routes` in `create_http_app`; Vite `base: "/studio/"`. OAuth tests run through `tests/oauth_stack.py` (Caddy stand-in).

- [x] **4. Slice 3 — Optional static token**
  - **Red:** `test_production_boots_with_per_user_auth_only`, `test_production_static_token_still_needs_a_pinned_actor`.
  - **Green:** `validate_http_startup_config` checks the static token only when it is set.

- [x] **5. Slice 4 — Topology and boot**
  - **Red:** `test_caddy_routes_follow_adr_041`, `test_stacks_run_studio_and_a_polling_worker`, `test_team_stack_enables_remote_mcp_and_migrates_at_boot`, `test_pocket_mcp_waits_for_migrated_database`, `test_image_ships_migrations_and_studio_dependencies`.
  - **Green:** `infra/Caddyfile`, `compose.yaml`, `compose.team.yaml`, `compose.prod.yaml`, `compose.pocket.yaml`, `infra/Dockerfile`, `python -m engine.migrations`; CI `stack-smoke` without `continue-on-error`.

- [x] **6. Docs, CI & Universal Quality Gate**
  - `scripts/stack_smoke.py team` and `pocket` pass locally and in CI; update `docs/MCP.md`, `docs/runbook.md`, `docs/plans/H1.md`, ADR-040/041 action items.
  - Pass `sh scripts/check.sh` to the end.
