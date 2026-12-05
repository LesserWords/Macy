"""FastAPI application factory for Macy Marketing Studio (ADR-036)."""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from typing import cast

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from engine import __version__, services
from engine.api.errors import PlainAPIError, plain_error_handler
from engine.api.routes_audit import router as audit_router
from engine.api.routes_auth import router as auth_router
from engine.api.routes_editorial import router as editorial_router
from engine.api.routes_mcp import router as mcp_router


def create_api_app(
    *, static_dir: Path | None = None, env: Mapping[str, str] | None = None
) -> FastAPI:
    """Create the FastAPI application wired strictly to engine.services."""
    del env
    app = FastAPI(title="Macy Studio API", version=__version__)
    for exc_type in (
        PlainAPIError,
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

    @app.get("/healthz")
    def healthz() -> dict[str, str]:
        return {"status": "ok"}

    web_dist = static_dir or (Path(__file__).resolve().parents[2] / "web" / "dist")
    if web_dist.is_dir():
        app.mount("/", StaticFiles(directory=str(web_dist), html=True), name="studio-spa")

    return app
