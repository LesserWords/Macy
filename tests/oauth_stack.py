"""Test-only stand-in for Caddy: one ASGI app that routes like `infra/Caddyfile` (ADR-041)."""

from __future__ import annotations

import secrets
import uuid
from typing import Any

from starlette.testclient import TestClient
from starlette.types import ASGIApp, Receive, Scope, Send

from engine.api.app import create_api_app
from engine.api.deps import CSRF_COOKIE_NAME, SESSION_COOKIE_NAME, sign_session_token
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


def sign_in_as(client: TestClient, *, user_id: uuid.UUID, email: str) -> None:
    """Give the test client a Studio session and CSRF cookie (ADR-040)."""
    client.cookies.set(SESSION_COOKIE_NAME, sign_session_token(user_id=user_id, email=email))
    client.cookies.set(CSRF_COOKIE_NAME, secrets.token_urlsafe(16))


def approve_consent(client: TestClient, *, request_id: str, workspace_slug: str) -> Any:
    """Approve OAuth consent as the signed-in Studio user (H1-05)."""
    return client.post(
        "/oauth/consent",
        data={
            "request_id": request_id,
            "workspace_slug": workspace_slug,
            "csrf_token": client.cookies.get(CSRF_COOKIE_NAME) or "",
        },
    )
