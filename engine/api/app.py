"""FastAPI application factory for Macy Marketing Studio (ADR-036)."""

from __future__ import annotations

import os
from collections.abc import Mapping
from pathlib import Path
from typing import cast

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from engine import __version__, bootstrap, capabilities, services
from engine.api.consent import CONSENT_ROUTES
from engine.api.errors import PlainAPIError, plain_error_handler
from engine.api.google_oidc import load_google_config
from engine.api.routes_admin import router as admin_router
from engine.api.routes_audit import router as audit_router
from engine.api.routes_auth import router as auth_router
from engine.api.routes_editorial import router as editorial_router
from engine.api.routes_mcp import router as mcp_router
from engine.mcp.oauth import build_authorization_server_routes, resolve_issuer
from engine.pipeline import ActiveRunExistsError


def create_api_app(
    *, static_dir: Path | None = None, env: Mapping[str, str] | None = None
) -> FastAPI:
    """Create the FastAPI application wired strictly to engine.services."""
    if env is None:  # Team stack: share the Pocket-mode secrets file with Streamlit.
        bootstrap.ensure_pocket_secrets()
    source = os.environ if env is None else env
    capabilities.check_default_capabilities(source)
    issuer = resolve_issuer(source)
    app = FastAPI(title="Macy Studio API", version=__version__)
    app.state.google = load_google_config(source)
    app.state.issuer = issuer
    for exc_type in (
        PlainAPIError,
        ActiveRunExistsError,
        *services.MCP_BUDGET_EXCEPTIONS,
        PermissionError,
        LookupError,
        ValueError,
    ):
        app.add_exception_handler(cast(type[Exception], exc_type), plain_error_handler)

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

    web_dist = static_dir or (Path(__file__).resolve().parents[2] / "web" / "dist")
    if web_dist.is_dir():
        # SPA under /studio/ until M16-03 (ADR-041 §3).
        app.mount("/studio", StaticFiles(directory=str(web_dist), html=True), name="studio-spa")

    return app
