"""M17-02 Red->Green: optional Railway deployment with one Caddy origin (ADR-045, #100)."""

from __future__ import annotations

import os
import re
import subprocess
import threading
import tomllib
from collections.abc import Generator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

import pytest

from engine import migrations
from scripts import post_deploy_smoke
from tests.test_deploy_script import _sh_executable

ROOT = Path(__file__).resolve().parent.parent
RAILWAY = ROOT / "infra" / "railway"
SECRET = re.compile(r"(?i)(password|secret|token|api_key|apikey)\s*=\s*\"[^\"$]+\"")


def _service(name: str) -> dict[str, Any]:
    path = ROOT / "railway.toml" if name == "studio" else RAILWAY / f"{name}.toml"
    return tomllib.loads(path.read_text(encoding="utf-8"))


def test_railway_services_build_from_infra_dockerfile_with_health() -> None:
    """studio, mcp, and worker build the shared image; studio migrates before deploy."""
    for name in ("studio", "mcp", "worker"):
        build = _service(name)["build"]
        assert build["builder"] == "DOCKERFILE", name
        assert build["dockerfilePath"] == "infra/Dockerfile", name
    for name in ("studio", "mcp"):
        assert _service(name)["deploy"]["healthcheckPath"] == "/healthz", name
    assert _service("studio")["deploy"]["preDeployCommand"] == ["python -m engine.migrations"]
    assert "--port 8000" in _service("studio")["deploy"]["startCommand"]
    assert "--port 8765" in _service("mcp")["deploy"]["startCommand"]
    assert "--worker" in _service("worker")["deploy"]["startCommand"]
    for name in ("caddy", "backup"):
        dockerfile = _service(name)["build"]["dockerfilePath"]
        assert dockerfile.startswith("infra/railway/"), name
        assert (ROOT / dockerfile).is_file(), name


def test_railway_caddy_keeps_one_origin_routes() -> None:
    """The public Caddy keeps the ADR-041 routes behind Railway's TLS edge."""
    caddy = (RAILWAY / "Caddyfile").read_text(encoding="utf-8")
    assert "auto_https off" in caddy
    assert ":{$PORT" in caddy
    assert "@mcp path /mcp* /.well-known/oauth-protected-resource*" in caddy
    assert "reverse_proxy mcp.railway.internal:8765" in caddy
    assert "reverse_proxy studio.railway.internal:8000" in caddy
    assert "Strict-Transport-Security" in caddy
    assert "trusted_proxies" in caddy
    dockerfile = (RAILWAY / "Caddy.Dockerfile").read_text(encoding="utf-8")
    assert "COPY infra/railway/Caddyfile /etc/caddy/Caddyfile" in dockerfile


def test_railway_adds_no_secrets_or_runtime_dependencies() -> None:
    """Railway stays optional: no secret values in its files, no Python dependency for it."""
    files = [ROOT / "railway.toml", *sorted(RAILWAY.iterdir())]
    offenders = [p.name for p in files if SECRET.search(p.read_text(encoding="utf-8"))]
    assert offenders == []
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    deps = [*project["dependencies"], *sum(project["optional-dependencies"].values(), [])]
    assert not [d for d in deps if "railway" in d.lower()]


def test_migrations_set_role_passwords_from_env() -> None:
    """Only roles whose password variable is set change; values are quoted, never raw."""

    class _Recorder:
        def __init__(self) -> None:
            self.queries: list[str] = []

        def execute(self, query: Any) -> None:
            self.queries.append(query.as_string(None))

    conn = _Recorder()
    changed = migrations.set_role_passwords(conn, {"APP_DB_PASSWORD": "s3cr'et"})  # type: ignore[arg-type]
    assert changed == ["app"]
    assert conn.queries == ["ALTER ROLE \"app\" PASSWORD 's3cr''et'"]
    assert migrations.set_role_passwords(_Recorder(), {}) == []  # type: ignore[arg-type]


def _run_backup(tmp_path: Path, aws_exit: int) -> tuple[subprocess.CompletedProcess[str], Path]:
    sh = _sh_executable()
    if not sh:
        pytest.skip("POSIX shell not available")
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    calls = tmp_path / "aws_calls.txt"
    scripts = {
        "pg_dump": 'while [ "$#" -gt 0 ]; do [ "$1" = "-f" ] && { shift; out="$1"; }; shift; done\n'
        'printf "PGDMP" > "$out"\n',
        "pg_restore": "exit 0\n",
        "aws": f'printf "%s\\n" "$*" >> "{calls.as_posix()}"\nexit {aws_exit}\n',
    }
    for name, body in scripts.items():
        (bin_dir / name).write_text(f"#!/usr/bin/env sh\n{body}", encoding="utf-8")
        (bin_dir / name).chmod(0o755)
    backup_dir = tmp_path / "backups"
    env = {
        **os.environ,
        "PATH": os.pathsep.join(
            [str(bin_dir), r"C:\Program Files\Git\usr\bin", os.environ.get("PATH", "")]
        ),
        "POSTGRES_PASSWORD": "test_pw",
        "BACKUP_DIR": str(backup_dir),
        "OFFSITE_BACKUP_DIR": str(tmp_path / "offsite"),
        "BACKUP_S3_URI": "s3://bucket/macy/",
    }
    res = subprocess.run(  # noqa: S603
        [sh, str(ROOT / "scripts" / "backup.sh"), "--once"],
        capture_output=True,
        text=True,
        env=env,
        check=False,
    )
    return res, calls


def test_backup_uploads_dump_to_s3_bucket(tmp_path: Path) -> None:
    """BACKUP_S3_URI sends each verified dump to the bucket under its own name."""
    res, calls = _run_backup(tmp_path, aws_exit=0)
    assert res.returncode == 0, res.stderr
    marker = (tmp_path / "backups" / ".last_backup_ok").read_text(encoding="utf-8").strip()
    upload = calls.read_text(encoding="utf-8").strip()
    assert upload.startswith("s3 cp ")
    assert upload.endswith(f" s3://bucket/macy/{marker}")


def test_backup_fails_closed_when_s3_upload_fails(tmp_path: Path) -> None:
    """A failed bucket upload fails the backup and clears the health marker."""
    res, _calls = _run_backup(tmp_path, aws_exit=1)
    assert res.returncode != 0
    assert "S3 upload failed" in res.stderr
    assert not (tmp_path / "backups" / ".last_backup_ok").exists()


class _Deployment(BaseHTTPRequestHandler):
    www_authenticate = True
    hsts = True

    def _send(self, status: int, body: str, extra: dict[str, str] | None = None) -> None:
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        if self.hsts:
            self.send_header("Strict-Transport-Security", "max-age=31536000")
        for key, value in (extra or {}).items():
            self.send_header(key, value)
        self.end_headers()
        self.wfile.write(body.encode("utf-8"))

    def do_GET(self) -> None:  # noqa: N802
        if self.path.startswith("/healthz"):
            self._send(200, '{"status":"ok"}')
        elif self.path.startswith("/.well-known/oauth-protected-resource"):
            self._send(200, '{"resource":"x/mcp","authorization_servers":["x"]}')
        else:
            self._send(200, "{}")

    def do_POST(self) -> None:  # noqa: N802
        self.rfile.read(int(self.headers.get("Content-Length", "0")))
        challenge = {"WWW-Authenticate": 'Bearer resource_metadata="x"'}
        self._send(401, "{}", challenge if self.www_authenticate else None)

    def log_message(self, format: str, *args: object) -> None:  # noqa: A002
        del format, args


@pytest.fixture
def deployment() -> Generator[tuple[str, type[_Deployment]], None, None]:
    class Handler(_Deployment):
        pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        yield f"http://127.0.0.1:{server.server_address[1]}", Handler
    finally:
        server.shutdown()
        server.server_close()


def test_check_oauth_passes_on_a_correct_deployment(
    deployment: tuple[str, type[_Deployment]],
) -> None:
    """Health, RFC 9728 metadata, a 401 challenge, and HSTS all pass."""
    base, _handler = deployment
    assert post_deploy_smoke.check_oauth_smoke(base, timeout=5) == {
        "health": True,
        "protected_resource": True,
        "mcp_challenge": True,
        "hsts": True,
    }


def test_check_oauth_fails_without_www_authenticate_or_hsts(
    deployment: tuple[str, type[_Deployment]],
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A missing challenge or HSTS header fails the CLI with a named reason."""
    base, handler = deployment
    handler.www_authenticate = False
    with pytest.raises(post_deploy_smoke.SmokeCheckError, match="WWW-Authenticate"):
        post_deploy_smoke.check_oauth_smoke(base, timeout=5)
    handler.www_authenticate = True
    handler.hsts = False
    with pytest.raises(post_deploy_smoke.SmokeCheckError, match="Strict-Transport-Security"):
        post_deploy_smoke.check_oauth_smoke(base, timeout=5)
    ui = {"url": base, "health": "ok", "j1_checked": False}
    monkeypatch.setattr(post_deploy_smoke, "run_post_deploy_smoke", lambda *_a, **_k: ui)
    assert post_deploy_smoke.main(["--url", base, "--check-oauth"]) == 1
    assert "Strict-Transport-Security" in capsys.readouterr().out
