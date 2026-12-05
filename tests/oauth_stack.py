"""Test-only stand-in for Caddy: one ASGI app that routes like `infra/Caddyfile` (ADR-041)."""

from __future__ import annotations

from starlette.types import ASGIApp, Receive, Scope, Send

from engine.api.app import create_api_app
from engine.mcp.server import create_mcp_server

MCP_PATHS = ("/mcp", "/.well-known/oauth-protected-resource")


def caddy_stack(*, mock: bool = False) -> ASGIApp:
    """Send MCP paths to the MCP app (resource server) and the rest to Studio (ADR-040)."""
    mcp_app = create_mcp_server(mock=mock, transport="streamable-http").create_http_app(
        host="127.0.0.1"
    )
    studio = create_api_app()

    async def route(scope: Scope, receive: Receive, send: Send) -> None:
        to_mcp = scope["type"] == "lifespan" or str(scope.get("path", "")).startswith(MCP_PATHS)
        await (mcp_app if to_mcp else studio)(scope, receive, send)

    return route
