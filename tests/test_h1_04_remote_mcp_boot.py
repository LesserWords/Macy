"""H1-04 tests: remote MCP boots behind the ADR-041 topology (ADR-038, ADR-040, ADR-041, #38)."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import pytest
import yaml
from starlette.testclient import TestClient

from engine.api.app import create_api_app
from engine.mcp.auth import validate_http_startup_config
from engine.mcp.oauth import resolve_issuer
from engine.mcp.server import create_mcp_server

INFRA = Path(__file__).resolve().parent.parent / "infra"
ISSUER = "https://m.test"
DEV = {"APP_ENV": "development"}


def _compose(name: str) -> dict[str, Any]:
    return dict(yaml.safe_load((INFRA / name).read_text(encoding="utf-8")))


def _command(service: dict[str, Any]) -> str:
    cmd = service["command"]
    return cmd if isinstance(cmd, str) else " ".join(cmd)


@pytest.mark.parametrize(
    ("env", "expected"),
    [
        ({"MCP_PUBLIC_URL": "https://mcp.example.com/"}, "https://mcp.example.com"),
        ({"DOMAIN": "macy.example.com"}, "https://macy.example.com"),
        ({"MCP_PUBLIC_URL": "https://a.example", "DOMAIN": "b.example"}, "https://a.example"),
        ({"MCP_PUBLIC_URL": "http://127.0.0.1:8765"}, "http://127.0.0.1:8765"),
        ({}, None),
        ({"DOMAIN": " "}, None),
    ],
)
def test_issuer_comes_from_public_https_origin(env: dict[str, str], expected: str | None) -> None:
    """Slice 1: Issuer is MCP_PUBLIC_URL, else https://$DOMAIN, else OAuth stays off."""
    assert resolve_issuer(env) == expected


def test_plain_http_public_url_stops_startup() -> None:
    """Slice 1: A non-loopback http:// origin cannot be an OAuth issuer (ADR-041 §5)."""
    with pytest.raises(ValueError, match="HTTPS"):
        resolve_issuer({"MCP_PUBLIC_URL": "http://macy.example.com"})


def test_studio_api_is_the_authorization_server() -> None:
    """Slice 2: Studio serves /oauth/* and the authorization-server metadata (ADR-040)."""
    app = create_api_app(env={**DEV, "MCP_PUBLIC_URL": ISSUER})
    with TestClient(app) as client:
        meta = client.get("/.well-known/oauth-authorization-server")
        assert meta.status_code == 200
        body = meta.json()
        assert body["issuer"].rstrip("/") == ISSUER
        assert body["registration_endpoint"] == f"{ISSUER}/oauth/register"
        assert body["authorization_endpoint"] == f"{ISSUER}/oauth/authorize"
        assert body["token_endpoint"] == f"{ISSUER}/oauth/token"
        assert client.post("/oauth/register", json={}).status_code == 400
        assert (
            client.get(
                "/oauth/consent", params={"request_id": "r"}, follow_redirects=False
            ).status_code
            == 302
        )


def test_studio_api_without_issuer_serves_no_oauth() -> None:
    """Slice 2: No HTTPS origin means no authorization server (personal access tokens only)."""
    with TestClient(create_api_app(env=DEV)) as client:
        assert client.get("/.well-known/oauth-authorization-server").status_code == 404
        assert client.post("/oauth/register", json={}).status_code in (404, 405)


def test_studio_spa_is_served_under_studio_path(tmp_path: Path) -> None:
    """Slice 2: The SPA lives under /studio/ until M16-03 (ADR-041 §3)."""
    (tmp_path / "index.html").write_text("<title>Macy Studio</title>", encoding="utf-8")
    with TestClient(create_api_app(static_dir=tmp_path, env=DEV)) as client:
        assert "Macy Studio" in client.get("/studio/").text
        assert client.get("/api/v1/auth/me").status_code == 401


def test_mcp_app_is_resource_server_only() -> None:
    """Slice 2: MCP serves /mcp and protected-resource metadata naming the Studio issuer."""
    bundle = create_mcp_server(
        mock=True, transport="streamable-http", env={**DEV, "MCP_PUBLIC_URL": ISSUER}
    )
    with TestClient(bundle.create_http_app()) as client:
        prm = client.get("/.well-known/oauth-protected-resource")
        assert prm.status_code == 200
        assert [s.rstrip("/") for s in prm.json()["authorization_servers"]] == [ISSUER]
        assert prm.json()["resource"] == f"{ISSUER}/mcp"
        challenge = client.post("/mcp", json={})
        assert challenge.status_code == 401
        assert "resource_metadata=" in challenge.headers["www-authenticate"]
        for path in ("/.well-known/oauth-authorization-server", "/register", "/oauth/consent"):
            assert client.get(path).status_code in (401, 404, 405), path


def test_mcp_app_without_issuer_uses_tokens_only() -> None:
    """Slice 1: No HTTPS origin: plain Bearer challenge and no OAuth metadata (ADR-041 §4)."""
    bundle = create_mcp_server(mock=True, transport="streamable-http", env=DEV)
    with TestClient(bundle.create_http_app()) as client:
        challenge = client.post("/mcp", json={})
        assert challenge.status_code == 401
        assert challenge.headers["www-authenticate"] == "Bearer"
        assert client.get("/.well-known/oauth-protected-resource").status_code in (401, 404)


def test_production_boots_with_per_user_auth_only() -> None:
    """Slice 3: No static MCP_AUTH_TOKEN is needed when per-user tokens are the only method."""
    config = validate_http_startup_config({"APP_ENV": "production"})
    assert config.auth_token == ""
    assert config.pinned_actor_email is None


def test_production_static_token_still_needs_a_pinned_actor() -> None:
    """Slice 3: A configured static token keeps its MCP_ACTOR_EMAIL requirement."""
    with pytest.raises(Exception, match="MCP_ACTOR_EMAIL"):
        validate_http_startup_config({"APP_ENV": "production", "MCP_AUTH_TOKEN": "s3cr3t-value"})


def test_caddy_routes_follow_adr_041() -> None:
    """Slice 4: Caddy sends each public path to the service named in ADR-041."""
    caddyfile = (INFRA / "Caddyfile").read_text(encoding="utf-8")
    routes = {
        path: upstream
        for paths, upstream in re.findall(
            r"@\w+ path ([^\n]+)\n\s*handle @\w+ \{\s*reverse_proxy (\S+)", caddyfile
        )
        for path in paths.split()
    }
    for path in ("/api/*", "/oauth/*", "/studio/*", "/.well-known/oauth-authorization-server*"):
        assert routes.get(path) == "studio:8000", path
    for path in ("/mcp*", "/.well-known/oauth-protected-resource*"):
        assert routes.get(path) == "mcp:8765", path
    assert re.search(r"handle \{\s*reverse_proxy app:8501", caddyfile)


@pytest.mark.parametrize("name", ["compose.yaml", "compose.team.yaml"])
def test_stacks_run_studio_and_a_polling_worker(name: str) -> None:
    """Slice 4: A studio uvicorn service exists and the worker runs its loop (`--worker`)."""
    services = _compose(name)["services"]
    assert "uvicorn" in _command(services["studio"])
    assert "--worker" in _command(services["worker"])


def test_team_stack_enables_remote_mcp_and_migrates_at_boot() -> None:
    """Slice 5: Team defaults include remote-mcp (ADR-038); app migrates before serving."""
    team = _compose("compose.team.yaml")
    env = team["x-team-env"]
    assert "remote-mcp" in env["MACY_DEFAULT_CAPABILITIES"]
    app_cmd = _command(team["services"]["app"])
    assert app_cmd.index("python -m engine.migrations") < app_cmd.index("streamlit run")
    for svc in ("mcp", "studio"):
        assert "DOMAIN" in team["services"][svc]["environment"], svc


def test_pocket_mcp_waits_for_migrated_database() -> None:
    """Slice 5: Pocket migrates at boot and `--profile mcp` starts after it (role `app` exists)."""
    services = _compose("compose.pocket.yaml")["services"]
    macy_cmd = _command(services["macy"])
    assert macy_cmd.index("python -m engine.migrations") < macy_cmd.index("streamlit run")
    assert services["mcp"]["depends_on"]["macy"]["condition"] == "service_healthy"


def test_image_ships_migrations_and_studio_dependencies() -> None:
    """Slice 5: Boot migrations need db/migrations in the image; studio needs the ui extra."""
    dockerfile = (INFRA / "Dockerfile").read_text(encoding="utf-8")
    runtime = dockerfile.split("AS runtime", maxsplit=1)[1]
    assert "COPY --chown=appuser:appuser db/migrations ./db/migrations" in runtime
    assert dockerfile.count("--extra ui") == 2
