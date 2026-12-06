"""M15-04 Red->Green tests: Connect AI drawer gets the public MCP URL from the server."""

from __future__ import annotations

import pytest
from starlette.testclient import TestClient


@pytest.mark.parametrize(
    ("env", "expected"),
    [
        ({"DOMAIN": "studio.example.com"}, "https://studio.example.com/mcp"),
        ({"MCP_PUBLIC_URL": "https://ai.example.com/"}, "https://ai.example.com/mcp"),
        ({}, None),
    ],
)
def test_connect_info_uses_public_origin(env: dict[str, str], expected: str | None) -> None:
    from engine.api.app import create_api_app

    with TestClient(create_api_app(env={"APP_ENV": "development", **env})) as client:
        resp = client.get("/api/v1/mcp/connect", headers={"Host": "evil.example"})
    assert resp.status_code == 200
    assert resp.json() == {"mcp_url": expected}
