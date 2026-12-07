"""H2-02 tests: stack smoke probes tell the ADR-041 topology from today's routing (#43)."""

from __future__ import annotations

import json
import threading
from collections.abc import Generator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from scripts import stack_smoke

Route = tuple[int, dict[str, str], str]
JSON = {"Content-Type": "application/json"}
HTML = {"Content-Type": "text/html"}
STREAMLIT: Route = (200, HTML, '<title>Streamlit</title><div id="root"></div>')

ADR_041_ROUTES: dict[tuple[str, str], Route] = {
    ("GET", "/.well-known/oauth-protected-resource"): (
        200,
        JSON,
        json.dumps({"resource": "https://m.test/mcp", "authorization_servers": ["https://m.test"]}),
    ),
    ("POST", "/mcp"): (
        401,
        {"WWW-Authenticate": 'Bearer resource_metadata="https://m.test/.well-known/x"'},
        "",
    ),
    ("GET", "/.well-known/oauth-authorization-server"): (
        200,
        JSON,
        json.dumps({"issuer": "https://m.test", "registration_endpoint": "https://m.test/r"}),
    ),
    ("POST", "/oauth/register"): (400, JSON, json.dumps({"error": "invalid_client_metadata"})),
    ("GET", "/api/v1/auth/me"): (401, JSON, json.dumps({"detail": "Not authenticated"})),
    ("GET", "/"): (200, HTML, "<title>Macy Studio</title><div id='root'></div>"),
    ("GET", "/api/v1/auth/setup"): (200, JSON, json.dumps({"needed": True})),
    ("GET", "/healthz"): (200, JSON, json.dumps({"status": "ok"})),
}
# Today's Team stack: MCP does not boot (502) and Caddy sends everything else to Streamlit.
TODAY_ROUTES: dict[tuple[str, str], Route] = {
    ("GET", "/_stcore/health"): (200, HTML, "ok"),
    ("POST", "/mcp"): (502, {}, ""),
    ("GET", "/.well-known/oauth-protected-resource"): (502, {}, ""),
}


def _serve(routes: dict[tuple[str, str], Route]) -> Generator[str, None, None]:
    class Handler(BaseHTTPRequestHandler):
        def _reply(self) -> None:
            if self.command == "POST":
                self.rfile.read(int(self.headers.get("Content-Length", 0)))
            status, headers, body = routes.get((self.command, self.path), STREAMLIT)
            self.send_response(status)
            for key, value in headers.items():
                self.send_header(key, value)
            self.end_headers()
            self.wfile.write(body.encode())

        do_GET = _reply
        do_POST = _reply

        def log_message(self, *_: object) -> None:
            return

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}"
    server.shutdown()


@pytest.fixture
def adr_041_stack() -> Generator[str, None, None]:
    yield from _serve(ADR_041_ROUTES)


@pytest.fixture
def today_stack() -> Generator[str, None, None]:
    yield from _serve(TODAY_ROUTES)


def test_team_probes_pass_on_adr_041_topology(adr_041_stack: str) -> None:
    assert stack_smoke.run_probes(stack_smoke.TEAM_PROBES, adr_041_stack) == []
    assert stack_smoke.main(["team", "--url", adr_041_stack]) == 0


def test_team_probes_name_every_misrouted_service_today(today_stack: str) -> None:
    failures = stack_smoke.run_probes(stack_smoke.TEAM_PROBES, today_stack)
    failed = {line.split(" (")[0] for line in failures}
    assert failed == {
        "mcp: protected-resource metadata",
        "mcp: 401 challenge",
        "studio: authorization-server metadata",
        "studio: oauth register",
        "studio: api",
        "studio: spa",
    }
    assert stack_smoke.main(["team", "--url", today_stack]) == 1


def test_pocket_probes_require_health_and_challenge(adr_041_stack: str, today_stack: str) -> None:
    assert stack_smoke.run_probes(stack_smoke.POCKET_PROBES, adr_041_stack) == []
    assert len(stack_smoke.run_probes(stack_smoke.POCKET_PROBES, today_stack)) == 2


def test_pocket_studio_probes_need_spa_and_api(
    adr_041_stack: str, today_stack: str, capsys: pytest.CaptureFixture[str]
) -> None:
    assert stack_smoke.main(["pocket-studio", "--url", adr_041_stack]) == 0
    assert stack_smoke.main(["pocket-studio", "--url", today_stack]) == 1
    failed = {line.split(" (")[0] for line in capsys.readouterr().err.splitlines()}
    assert failed == {"studio: spa", "studio: setup api"}


def test_checks_reject_plain_http_issuer_and_missing_rfc9728_hint() -> None:
    json_lc = {"content-type": "application/json"}  # fetch() lower-cases header names
    insecure = (
        200,
        json_lc,
        json.dumps({"issuer": "http://0.0.0.0:8765", "registration_endpoint": ""}),
    )
    assert "not HTTPS" in str(stack_smoke.TEAM_PROBES[2].check(insecure))
    plain = (401, {"www-authenticate": "Bearer"}, "")
    assert "resource_metadata" in str(stack_smoke.TEAM_PROBES[1].check(plain))
    assert "invalid JSON" in str(stack_smoke.TEAM_PROBES[4].check((401, json_lc, "<html>")))


def test_unreachable_stack_reports_connection_failure() -> None:
    status, _, body = stack_smoke.fetch("http://127.0.0.1:9/", "GET", timeout=2)
    assert status == 0
    assert body
