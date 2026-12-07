# Proposal

**Plan Item:** `M16-03` — Remove Streamlit (slice 2 of 3)
**Issue:** #28
**Features:** `F01`, `F19`, `F20`, `F22`
**ADRs:** `ADR-014`, `ADR-036`, `ADR-040`

## Why

Slice 1 made Studio the only browser surface. `app.py`, the Streamlit sign-in (`engine/auth.py`), and the `streamlit` dependency are now dead code with their own secrets (`AUTH_COOKIE_SECRET`) and a second Google redirect URI.

## What Changes

- Delete `app.py`, `.streamlit/`, `engine/auth.py`, and the deploy `secrets.toml` examples. `FakeIdentityForbiddenError` moves to `engine/mcp/errors.py` (MCP still refuses `MACY_TEST_USER_EMAIL` in production).
- Remove `streamlit[auth]` from `pyproject.toml` and `uv.lock`; `engine/i18n.py` keeps only the context-variable locale.
- Remove `AUTH_COOKIE_SECRET`, `AUTH_REDIRECT_URI`, `AUTH_MODE`, and `STREAMLIT_SECRETS_FILE` from Compose, env examples, Pocket secret bootstrap, and `deploy.sh`.
- Tests: delete Streamlit AppTest and Streamlit-helper tests; their behavior has Studio or API tests (`M15`/`M16`). Port the Playwright journeys `J-POCKET` and `J-TEAM` to Studio; delete the Streamlit-only Mode 1 web journey (Gate 1 and Draft Studio flows are covered by `J-STUDIO`, `J-TEAM`, and the API tests).

## Capabilities

### New Capabilities
- None.

### Modified Capabilities
- `operations`: no Streamlit runtime, dependency, or separate sign-in.
