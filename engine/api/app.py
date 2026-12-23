"""FastAPI application factory for Macy Marketing Studio (ADR-036)."""

from __future__ import annotations

import os
from collections.abc import AsyncIterator, Mapping
from contextlib import asynccontextmanager
from pathlib import Path
from typing import cast

import psycopg
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException
from starlette.responses import Response
from starlette.types import Scope

from engine import __main__ as engine_main
from engine import __version__, bootstrap, capabilities, services
from engine.api.consent import CONSENT_ROUTES
from engine.api.errors import (
    PlainAPIError,
    plain_error_handler,
    request_validation_handler,
    unsaved_text_handler,
)
from engine.api.google_oidc import load_google_config
from engine.api.routes_admin import router as admin_router
from engine.api.routes_audit import router as audit_router
from engine.api.routes_auth import router as auth_router
from engine.api.routes_editorial import router as editorial_router
from engine.api.routes_mcp import router as mcp_router
from engine.mcp.oauth import build_authorization_server_routes, resolve_issuer
from engine.pipeline import ActiveRunExistsError

# The longest article (200,000 characters) fits, also with escaped accents. Same value: Caddyfiles.
MAX_BODY_BYTES = 2 * 1024 * 1024


class _StudioFiles(StaticFiles):
    """Serve `index.html` for Studio screen paths such as `/configuracoes/fontes` (M18-03)."""

    async def get_response(self, path: str, scope: Scope) -> Response:
        try:
            return await super().get_response(path, scope)
        except HTTPException as exc:
            parts = Path(path).parts  # `path` uses OS separators
            if parts[:1] == ("api",):  # an unknown API route is 404 for every method
                raise HTTPException(status_code=404) from exc
            # Files and `.well-known` keep their 404.
            if exc.status_code != 404 or any("." in p for p in parts):
                raise
            return await super().get_response("index.html", scope)


def create_api_app(
    *, static_dir: Path | None = None, env: Mapping[str, str] | None = None
) -> FastAPI:
    """Create the FastAPI application wired strictly to engine.services."""
    if env is None:  # Pocket mode: load or create the persistent encryption key.
        bootstrap.ensure_pocket_secrets()
    source = os.environ if env is None else env
    capabilities.check_default_capabilities(source)
    issuer = resolve_issuer(source)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        engine_main.start_embedded_worker()  # no-op unless EMBEDDED_WORKER=true (Pocket)
        yield

    app = FastAPI(
        title="Macy Studio API",
        version=__version__,
        lifespan=lifespan,
        max_body_size=MAX_BODY_BYTES,
    )
    app.state.google = load_google_config(source)
    app.state.issuer = issuer
    for exc_type in (
        PlainAPIError,
        ActiveRunExistsError,
        *services.MCP_BUDGET_EXCEPTIONS,
        PermissionError,
        LookupError,
        ValueError,
        services.SafeHTTPError,
        services.DraftChanged,
    ):
        app.add_exception_handler(cast(type[Exception], exc_type), plain_error_handler)

    app.add_exception_handler(RequestValidationError, request_validation_handler)
    app.add_exception_handler(psycopg.DataError, unsaved_text_handler)

    app.include_router(auth_router)
    app.include_router(editorial_router)
    app.include_router(audit_router)
    app.include_router(mcp_router)
    app.include_router(admin_router)
    if issuer:  # OAuth 2.1 authorization server (ADR-040); off without an HTTPS origin.
        app.router.routes.extend([*build_authorization_server_routes(issuer), *CONSENT_ROUTES])

    @app.get("/healthz")
    def healthz() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/studio", include_in_schema=False)
    @app.get("/studio/{_rest:path}", include_in_schema=False)
    def old_studio_path(request: Request) -> RedirectResponse:
        """Links made before M16-03 (`/studio/?invite=…`) keep working at `/`."""
        query = request.url.query
        return RedirectResponse(f"/?{query}" if query else "/", status_code=308)

    web_dist = static_dir or (Path(__file__).resolve().parents[2] / "web" / "dist")
    if web_dist.is_dir():  # mounted last: API, OAuth, and health routes win (ADR-041 §3 ended)
        app.mount("/", _StudioFiles(directory=str(web_dist), html=True), name="studio-spa")

    return app
