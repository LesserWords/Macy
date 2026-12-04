# Tasks
1. [ ] Write failing Red tests (`tests/test_m14_01_user_mcp_tokens.py` + `tests/test_tenant_scoping.py`).
2. [ ] Add `db/migrations/20261204000002_user_mcp_tokens.sql` and update `db/schema.sql`.
3. [ ] Register `RemoteMcpCapability` (`remote-mcp`) in `engine/capabilities/builtins.py` and `pyproject.toml`.
4. [ ] Implement token store + services in `engine/db.py` and `engine/services.py`.
5. [ ] Wire `TokenVerifier` and request-scoped actor resolution in `engine/mcp/auth.py` and `engine/mcp/server.py`.
6. [ ] Run `sh scripts/check.sh` and OpenSpec validation.
