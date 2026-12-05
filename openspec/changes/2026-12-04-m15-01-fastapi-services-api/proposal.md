# M15-01: Modular `engine/api/` (`macy[ui]`), Auth Sessions & Boundary Isolation

## Why
Non-technical marketers need a responsive web API backing the Marketing Studio SPA (`ADR-036`) without bloating `macy[core]` (`--stateless` CLI / `stdio` MCP) or bypassing `engine.services` and tenant isolation.

## What Changes
1. Add `fastapi>=0.115` and `uvicorn[standard]>=0.32` strictly to `[project.optional-dependencies].ui` in `pyproject.toml` (never in `[core]`).
2. Add an `import-linter` contract forbidding `engine.api` from importing `engine.db`.
3. Implement `engine/api/` (`app.py`, `deps.py`, `errors.py`, `routes_auth.py`, `routes_editorial.py`, `routes_audit.py`, `routes_mcp.py`) with `HttpOnly` signed session cookies, CSRF header validation on state-changing requests, plain-language `{code, user_message, recovery_hint}` error mapping, and tenant-scoped endpoints (`/api/v1/capabilities`, `/api/v1/home`, `/api/v1/ideas`, `/api/v1/drafts`, `/api/v1/audits/url`, `/api/v1/mcp/tokens`).
