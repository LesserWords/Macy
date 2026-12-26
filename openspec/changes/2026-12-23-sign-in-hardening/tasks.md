# Tasks — sign-in hardening

## Vertical Slices (`Red → Green → Refactor`)

- [x] **S1. Uniform sign-in failure, validation answers and request size**
  - **Red:** `tests/test_sign_in_hardening.py`.
  - **Green:** `engine/passwords.py`; `engine/services.py`; `engine/api/errors.py`; `engine/api/app.py`; `engine/api/deps.py`; `engine/api/google_oidc.py`; `engine/contracts.py`; `infra/Caddyfile`; `infra/railway/Caddyfile`; `pyproject.toml`.
  - **Verify:** `uv run pytest tests/test_sign_in_hardening.py`.
