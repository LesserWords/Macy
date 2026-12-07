"""M14-03 Red->Green tests: Connect Your AI UI wizard, i18n parity, and RFC 9728 smoke."""

from __future__ import annotations

import json
from typing import Any
from unittest.mock import patch

import pytest

from scripts import post_deploy_smoke


class _FakeSmokeResp:
    def __init__(self, status: int, payload: Any) -> None:
        self.status = status
        self._body = json.dumps(payload).encode("utf-8")
        self.headers: dict[str, str] = {"content-type": "application/json"}

    def read(self) -> bytes:
        return self._body

    def __enter__(self) -> _FakeSmokeResp:
        return self

    def __exit__(self, *_args: Any) -> None:
        return None


def _fake_smoke_urlopen(req: Any, **_kwargs: Any) -> _FakeSmokeResp:
    url = str(req.full_url)
    if url.endswith("/.well-known/oauth-protected-resource"):
        return _FakeSmokeResp(
            200,
            {
                "resource": "https://mcp.acme.example/mcp",
                "authorization_servers": ["https://mcp.acme.example"],
            },
        )
    if not req.headers.get("Authorization"):
        return _FakeSmokeResp(401, {"error": "unauthorized"})
    method = json.loads((req.data or b"{}").decode("utf-8")).get("method")
    if method == "initialize":
        return _FakeSmokeResp(200, {"jsonrpc": "2.0", "id": 1, "result": {}})
    if method == "notifications/initialized":
        return _FakeSmokeResp(202, {})
    return _FakeSmokeResp(
        200,
        {
            "jsonrpc": "2.0",
            "id": 2,
            "result": {"structuredContent": {"ok": True, "workspaces": [{"slug": "acme"}]}},
        },
    )


def _bad_prm_urlopen(req: Any, **_kwargs: Any) -> _FakeSmokeResp:
    if str(req.full_url).endswith("/.well-known/oauth-protected-resource"):
        return _FakeSmokeResp(404, {"error": "not found"})
    return _FakeSmokeResp(401, {"error": "unauthorized"})


def test_post_deploy_smoke_checks_rfc9728_metadata() -> None:
    """check_mcp_smoke verifies 401 /mcp, 200 RFC 9728 metadata, and authenticated tool call."""
    with patch("scripts.post_deploy_smoke.urllib.request.urlopen", side_effect=_fake_smoke_urlopen):
        res = post_deploy_smoke.check_mcp_smoke(
            "https://mcp.acme.example",
            mcp_token="macy_pat_test_token",  # noqa: S106
            check_oauth_discovery=True,
        )
    assert res == {"unauth_401": True, "oauth_metadata": True, "auth_verified": True}

    with (
        patch("scripts.post_deploy_smoke.urllib.request.urlopen", side_effect=_bad_prm_urlopen),
        pytest.raises(post_deploy_smoke.SmokeCheckError, match="oauth-protected-resource"),
    ):
        post_deploy_smoke.check_mcp_smoke(
            "https://mcp.acme.example",
            check_oauth_discovery=True,
        )
