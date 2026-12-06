# M15-01 Design

- **Zero-Bloat Packaging:** `fastapi` and `uvicorn[standard]` live strictly in `pyproject.toml` `[ui]`. `engine/cli.py` and `engine/mcp/` never import `engine.api`, `fastapi`, or `uvicorn` on `--stateless` / `stdio`.
- **Services Boundary:** `engine/api/` imports only `engine.services`, `engine.capabilities`, `engine.auth`, and `engine.contracts` (enforced by `lint-imports` contract `API imports services and contracts only`).
- **Session & CSRF Security:** `/api/v1/auth/login` verifies PBKDF2 passwords via `services.authenticate_local_user`, signs an HMAC-SHA256 `HttpOnly`, `SameSite=Lax` cookie (`macy_session`), and sets a readable `macy_csrf` token. All mutating `POST`/`PATCH`/`DELETE` routes (except `/api/v1/auth/login`) require `X-CSRF-Token` matching `macy_csrf`.
- **Plain-Language Errors:** `CapReachedError`, `PermissionError`, `ValueError`, and `LookupError` map to `{code, user_message, recovery_hint}` JSON without stack traces.
