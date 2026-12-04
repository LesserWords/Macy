# M14-01: Opt-In `remote-mcp` Capability, `user_mcp_tokens` Store & RBAC `TokenVerifier`

## Why
Currently, `streamable-http` MCP uses a single shared `MCP_AUTH_TOKEN` and pinned `MCP_ACTOR_EMAIL` from `.env`, which prevents per-user RBAC, individual token revocation, and self-service IDE/AI connector onboarding (`ADR-038`). Meanwhile, `macy[core]` `--stateless` `stdio` and Solo Pocket users must not incur any OAuth/HTTP overhead or mandatory token setup.

## What Changes
1. Add `RemoteMcpCapability` (`remote-mcp`) with `default_enabled = False` in `engine/capabilities/builtins.py` and `pyproject.toml`.
2. Add `user_mcp_tokens` migration (`db/migrations/20261204000002_user_mcp_tokens.sql`) and `db/schema.sql` entry storing SHA-256 `token_hash`, `token_prefix`, `name`, `workspace_id`, `user_id`, `expires_at`, `revoked_at`, and `last_used_at`.
3. Add `create_user_mcp_token`, `list_user_mcp_tokens`, `revoke_user_mcp_token`, and `verify_user_mcp_token` in `engine/db.py` and `engine/services.py` with `events` audit rows and tenant-scoped revocation.
4. Wire per-user Bearer PAT verification (`macy_pat_...`) into `engine/mcp/auth.py` and `engine/mcp/server.py` while keeping `macy mcp --transport stdio --stateless` free of DB and OAuth imports.
