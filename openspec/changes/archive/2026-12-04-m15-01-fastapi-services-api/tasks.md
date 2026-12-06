# Tasks
1. [ ] Write failing Red tests (`tests/test_m15_01_fastapi_api.py` + `tests/test_tenant_scoping.py`).
2. [ ] Add `fastapi` + `uvicorn[standard]` to `[ui]` in `pyproject.toml` and add `engine.api` `import-linter` contract.
3. [ ] Implement `engine/api/` (`app.py`, `deps.py`, `errors.py`, `routes_auth.py`, `routes_editorial.py`, `routes_audit.py`, `routes_mcp.py`).
4. [ ] Run `sh scripts/check.sh` (`100%` diff-cover, `>= 90%` branch coverage).
