# Proposal

**Plan Item:** `M16-03` — Studio cutover (slice 1 of 3)
**Issue:** #28
**Features:** `F19`, `F20`, `F22`
**ADRs:** `ADR-036`, `ADR-040`, `ADR-041`

## Why

Every `M16` parity row has a Studio screen. Users still reach Streamlit at `/`, and Pocket serves only Streamlit. `ADR-041` §3 ends when Studio serves `/`.

## What Changes

- **Serving:** the SPA serves at `/`; `/studio` and `/studio/*` redirect to `/` and keep the query, so `?invite=` links made before the cutover still work. Google sign-in, join, and consent redirects point to `/`.
- **Worker:** the Studio API starts the embedded worker at startup when `EMBEDDED_WORKER=true` (Streamlit did this before).
- **Stacks:** no Compose file runs Streamlit. Pocket `macy` runs migrations, then `uvicorn engine.api.app:create_api_app --factory` on port `8000`. Team `studio` runs migrations before uvicorn; worker, MCP, and Caddy wait for `studio`. Caddy sends every path that is not MCP to `studio:8000`. The image exposes `8000` and starts uvicorn.
- **Smoke:** stack smoke probes the SPA at `/` and adds a `pocket-studio` probe set.

## Out of Scope

- Deleting `app.py`, `engine/auth.py`, `.streamlit/`, the `streamlit` dependency, and the Streamlit tests: slice 2.
- Guide sweep and ADR status changes: slice 3.

## Capabilities

### New Capabilities
- None.

### Modified Capabilities
- `operations`: Studio is the only browser surface in every stack.
