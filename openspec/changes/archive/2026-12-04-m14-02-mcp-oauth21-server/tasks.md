# Tasks
1. [ ] Write failing Red tests (`tests/test_m14_02_mcp_oauth21.py` + `tests/test_tenant_scoping.py`).
2. [ ] Add `db/migrations/20261204000003_mcp_oauth21.sql` and update `db/schema.sql`.
3. [ ] Implement OAuth client/grant store and services in `engine/db.py` and `engine/services.py`.
4. [ ] Implement `engine/mcp/oauth.py` and wire into `engine/mcp/server.py`.
5. [ ] Update `docs/MCP.md` (~80% ASD-STE100 + Mermaid sequence diagram).
6. [ ] Run `sh scripts/check.sh` and OpenSpec validation.
