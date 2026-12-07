"""M16-03 Red->Green tests: Studio serves at `/` and stacks run Studio, not Streamlit (#28)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
import yaml
from starlette.testclient import TestClient

from engine.api.app import create_api_app

ROOT = Path(__file__).resolve().parent.parent
INFRA = ROOT / "infra"
DEV = {"APP_ENV": "development"}
COMPOSE_FILES = (
    "compose.yaml",
    "compose.prod.yaml",
    "compose.override.yaml",
    "compose.e2e.yaml",
    "compose.team.yaml",
    "compose.pocket.yaml",
)


class _ComposeLoader(yaml.SafeLoader):
    """Reads Compose `!reset` tags (compose.prod.yaml) as null."""


_ComposeLoader.add_constructor("!reset", lambda _loader, _node: None)


def _services(name: str) -> dict[str, Any]:
    text = (INFRA / name).read_text(encoding="utf-8")
    return dict(yaml.load(text, Loader=_ComposeLoader)["services"])  # noqa: S506 - SafeLoader subclass


def _command(service: dict[str, Any]) -> str:
    cmd = service["command"]
    return cmd if isinstance(cmd, str) else " ".join(cmd)


def test_spa_serves_at_root_and_old_studio_links_redirect(tmp_path: Path) -> None:
    (tmp_path / "index.html").write_text("<title>Macy Studio</title>", encoding="utf-8")
    with TestClient(create_api_app(static_dir=tmp_path, env=DEV)) as client:
        assert "Macy Studio" in client.get("/").text
        assert client.get("/healthz").json() == {"status": "ok"}
        assert client.get("/api/v1/auth/me").status_code == 401
        old = client.get("/studio/?invite=abc", follow_redirects=False)
        assert old.status_code in (301, 308)
        assert old.headers["location"] == "/?invite=abc"
        assert client.get("/studio", follow_redirects=False).headers["location"] == "/"


def test_api_starts_the_embedded_worker(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[bool] = []
    monkeypatch.setattr("engine.__main__.start_embedded_worker", lambda: calls.append(True))
    with TestClient(create_api_app(env=DEV)):
        pass
    assert calls == [True]


@pytest.mark.parametrize("name", COMPOSE_FILES)
def test_no_stack_runs_streamlit(name: str) -> None:
    text = (INFRA / name).read_text(encoding="utf-8")
    for legacy in ("streamlit", "8501", "app.py", ".streamlit", "AUTH_COOKIE_SECRET"):
        assert legacy not in text, (name, legacy)
    assert "app" not in _services(name)


def test_pocket_serves_studio_with_embedded_worker() -> None:
    macy = _services("compose.pocket.yaml")["macy"]
    cmd = _command(macy)
    assert cmd.index("python -m engine.migrations") < cmd.index(
        "uvicorn engine.api.app:create_api_app --factory"
    )
    assert macy["environment"]["EMBEDDED_WORKER"] == "true"
    assert "8000" in " ".join(macy["ports"])


def test_team_studio_migrates_and_caddy_sends_the_rest_to_studio() -> None:
    services = _services("compose.team.yaml")
    cmd = _command(services["studio"])
    assert cmd.index("python -m engine.migrations") < cmd.index("uvicorn")
    for svc in ("worker", "mcp", "caddy"):
        assert "studio" in services[svc]["depends_on"], svc
    caddyfile = (INFRA / "Caddyfile").read_text(encoding="utf-8")
    assert "reverse_proxy app:" not in caddyfile
    assert caddyfile.rstrip().endswith("reverse_proxy studio:8000\n    }\n}".rstrip())


def test_image_runs_studio() -> None:
    dockerfile = (INFRA / "Dockerfile").read_text(encoding="utf-8")
    assert "app.py" not in dockerfile
    assert ".streamlit" not in dockerfile
    assert "EXPOSE 8000" in dockerfile
    assert "uvicorn" in dockerfile.rsplit("CMD", 1)[1]
