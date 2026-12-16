"""M18-03 R4: each Studio screen has a path, so a reload or a shared link opens it."""

from __future__ import annotations

from pathlib import Path

from starlette.testclient import TestClient

from engine.api.app import create_api_app

DEV = {"APP_ENV": "development"}


def test_screen_paths_serve_the_studio_but_api_and_files_still_404(tmp_path: Path) -> None:
    (tmp_path / "index.html").write_text("<title>Macy Studio</title>", encoding="utf-8")
    with TestClient(create_api_app(static_dir=tmp_path, env=DEV)) as client:
        for path in ("/ideias", "/configuracoes/fontes", "/rascunhos/abc-123"):
            res = client.get(path)
            assert res.status_code == 200, path
            assert "Macy Studio" in res.text
        assert client.get("/api/v1/no-such-route").status_code == 404
        assert client.get("/assets/missing.js").status_code == 404
        assert client.get("/.well-known/oauth-authorization-server").status_code == 404
