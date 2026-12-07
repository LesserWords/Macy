# Design

## Context

`ADR-041` put the SPA under `/studio/` while Streamlit kept `/`. Team and dev stacks already run a `studio` uvicorn service; Pocket runs one `macy` container with Streamlit and the embedded worker.

## Decisions

1. **Mount the SPA last at `/`.** API, OAuth, and health routes are registered first, so they win; unknown paths get the static 404.
2. **Redirect `/studio/*` to `/` with the query.** Old invite links (`/studio/?invite=…`) keep working. A `308` keeps the method.
3. **Start the worker in the API lifespan.** `engine.__main__.start_embedded_worker` already holds the advisory lock and the once-only guard; the API only calls it.
4. **Keep the service name `studio`** in Team and dev stacks; delete `app`. Pocket keeps `macy` so existing volumes and docs stay valid. Pocket port changes from `8501` to `8000` (`MACY_PORT` still overrides the host port).

## Risks

- **Bookmarks to `:8501`** stop working on Pocket. Mitigation: guides name the new port (slice 3).
- **Google redirect URI** for Streamlit (`/oauth2callback`) is no longer served. Mitigation: owner step in the PR body; Studio uses `/api/v1/auth/google/callback`.
