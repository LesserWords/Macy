"""LLM transport pinned to checked addresses; bounded, cached host lookup (#151, ADR-016/031)."""

from __future__ import annotations

import ipaddress
import json
import socket
import threading
import time
from collections import Counter
from collections.abc import Callable, Iterator
from decimal import Decimal
from functools import partial
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

import pytest
from pydantic import SecretStr

_REAL_GETADDRINFO = socket.getaddrinfo
_PUBLIC = "198.51.100.7"  # TEST-NET-2: not local, no host behind it
_COMPLETION = {
    "id": "c1",
    "object": "chat.completion",
    "created": 0,
    "model": "m",
    "choices": [
        {
            "index": 0,
            "message": {"role": "assistant", "content": "ok"},
            "finish_reason": "stop",
        }
    ],
}


class _Server:
    """Local LLM stand-in that records the Host header of every request."""

    def __init__(self, redirect_to: str | None = None) -> None:
        self.hosts: list[str] = []
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self) -> None:  # noqa: N802
                outer.hosts.append(self.headers.get("Host", ""))
                self.rfile.read(int(self.headers.get("Content-Length", "0")))
                if redirect_to is not None:
                    self.send_response(302)
                    self.send_header("Location", redirect_to)
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
                body = json.dumps(_COMPLETION).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *_args: Any) -> None:
                return

        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.port = self.httpd.server_address[1]
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def close(self) -> None:
        self.httpd.shutdown()
        self.httpd.server_close()


@pytest.fixture
def server() -> Iterator[_Server]:
    srv = _Server()
    yield srv
    srv.close()


def _fake_dns(monkeypatch: pytest.MonkeyPatch, answers: dict[str, list[list[str]]]) -> Counter[str]:
    """Each lookup of a name takes the next answer (the last one repeats); IPs pass through."""
    calls: Counter[str] = Counter()

    def getaddrinfo(host: Any, port: Any, *args: Any, **kwargs: Any) -> list[Any]:
        try:
            ipaddress.ip_address(str(host))
        except ValueError:
            pass
        else:
            return _REAL_GETADDRINFO(host, port, *args, **kwargs)
        name = str(host)
        if name not in answers:
            raise socket.gaierror(socket.EAI_NONAME, "not found")
        seq = answers[name]
        ips = seq[min(calls[name], len(seq) - 1)]
        calls[name] += 1
        return [
            (
                socket.AF_INET6 if ":" in ip else socket.AF_INET,
                socket.SOCK_STREAM,
                6,
                "",
                (ip, port or 0),
            )
            for ip in ips
        ]

    monkeypatch.setattr(socket, "getaddrinfo", getaddrinfo)
    return calls


def _adapter(base_url: str, **extra: Any) -> Any:
    from engine.integrations.openai_compat import UniversalOpenAILLM

    return UniversalOpenAILLM(
        settings=UniversalOpenAILLM.Settings(
            base_url=base_url, api_key=SecretStr("sk-own"), timeout_seconds=1.0, **extra
        )
    )


def _run(call: Callable[[], Any]) -> BaseException | None:
    try:
        call()
    except Exception as exc:  # noqa: BLE001 — the test asserts on the error chain
        return exc
    return None


def _chain(exc: BaseException | None) -> str:
    parts: list[str] = []
    while exc is not None:
        parts.append(str(exc))
        exc = exc.__cause__ or exc.__context__
    return " | ".join(parts)


def test_call_connects_to_the_checked_address_after_dns_changes(
    monkeypatch: pytest.MonkeyPatch, server: _Server
) -> None:
    calls = _fake_dns(monkeypatch, {"llm.test": [["127.0.0.1"], [_PUBLIC]]})
    adapter = _adapter(f"http://llm.test:{server.port}/v1")

    assert adapter.call_cost_usd() == Decimal("0")
    error = _run(lambda: adapter.complete("hi"))

    assert server.hosts == [f"llm.test:{server.port}"], _chain(error)
    assert error is None
    assert calls["llm.test"] == 1


def test_rebinding_after_the_cache_expires_is_refused(
    monkeypatch: pytest.MonkeyPatch, server: _Server
) -> None:
    from engine import safe_http

    monkeypatch.setattr(safe_http, "LOOKUP_CACHE_SECONDS", 0.0, raising=False)
    _fake_dns(monkeypatch, {"llm.test": [["127.0.0.1"], [_PUBLIC]]})
    adapter = _adapter(f"http://llm.test:{server.port}/v1")

    assert adapter.call_cost_usd() == Decimal("0")
    error = _run(lambda: adapter.complete("hi"))

    assert server.hosts == []
    assert "Unknown cost" in _chain(error)


@pytest.mark.parametrize("price", [{}, {"unit_cost_usd": Decimal("0.02")}])
def test_redirect_to_a_public_host_is_not_followed(
    monkeypatch: pytest.MonkeyPatch, price: dict[str, Any]
) -> None:
    srv = _Server(redirect_to="http://paid.example/v1/chat/completions")
    try:
        calls = _fake_dns(monkeypatch, {"llm.test": [["127.0.0.1"]], "paid.example": [[_PUBLIC]]})
        adapter = _adapter(f"http://llm.test:{srv.port}/v1", **price)

        error = _run(lambda: adapter.complete("hi"))

        assert calls["paid.example"] == 0
        assert srv.hosts == [f"llm.test:{srv.port}"]
        assert error is not None
    finally:
        srv.close()


def test_slow_resolver_times_out_as_not_local(monkeypatch: pytest.MonkeyPatch) -> None:
    from engine import safe_http

    monkeypatch.setattr(safe_http, "LOOKUP_TIMEOUT_SECONDS", 0.1, raising=False)
    release = threading.Event()

    def slow(host: Any, port: Any, *_args: Any, **_kwargs: Any) -> list[Any]:
        release.wait(3)
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("10.0.0.7", port or 0))]

    monkeypatch.setattr(socket, "getaddrinfo", slow)
    try:
        started = time.monotonic()
        local = safe_http.resolves_to_local_only("slow.test")
        with pytest.raises(ValueError, match="Unknown cost"):
            _adapter("http://slow.test/v1", free_local=True).call_cost_usd()
        elapsed = time.monotonic() - started
    finally:
        release.set()

    assert local is False
    assert elapsed < 1.5


def test_lookup_is_cached_per_host(monkeypatch: pytest.MonkeyPatch) -> None:
    from engine import safe_http

    calls = _fake_dns(monkeypatch, {"ollama.lan": [["10.0.0.7"]]})

    assert safe_http.resolves_to_local_only("ollama.lan") is True
    assert safe_http.resolves_to_local_only("ollama.lan") is True
    adapter = _adapter("http://ollama.lan:11434/v1", free_local=True)
    assert adapter.call_cost_usd() == Decimal("0")
    assert calls["ollama.lan"] == 1


def test_private_endpoint_without_price_needs_an_explicit_free_choice(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _fake_dns(
        monkeypatch,
        {
            "proxy.lan": [["192.168.1.20"]],
            "localhost": [["127.0.0.1", "::1"]],
            "mapped.lo": [["::ffff:127.0.0.1"]],
        },
    )

    lan = _adapter("http://proxy.lan:4000/v1")
    with pytest.raises(ValueError, match="Unknown cost"):
        lan.call_cost_usd()
    with pytest.raises(ValueError, match="Unknown cost"):
        lan.healthcheck()

    assert _adapter("http://localhost:11434/v1").call_cost_usd() == Decimal("0")
    assert _adapter("http://mapped.lo:11434/v1").call_cost_usd() == Decimal("0")
    assert _adapter("http://proxy.lan:4000/v1", free_local=True).call_cost_usd() == Decimal("0")
    priced = _adapter("http://proxy.lan:4000/v1", unit_cost_usd=Decimal("0.01"))
    assert priced.call_cost_usd() == Decimal("0.01")


def test_priced_endpoint_that_resolves_to_metadata_is_refused(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from engine.integrations.openai_compat import validate_llm_base_url

    _fake_dns(
        monkeypatch,
        {
            "meta.test": [["169.254.169.254"]],
            "ula.test": [["fd00:ec2::254"]],
            "mapped.test": [["::ffff:169.254.169.254"]],
        },
    )
    with pytest.raises(ValueError, match="link-local"):
        validate_llm_base_url("http://[fd00:ec2::254]/v1")

    for host in ("meta.test", "ula.test", "mapped.test"):
        adapter = _adapter(f"http://{host}/v1", unit_cost_usd=Decimal("0.02"))
        assert adapter.call_cost_usd() == Decimal("0.02")  # priced: checked at connect
        error = _run(partial(adapter.complete, "hi"))
        assert "link-local, metadata" in _chain(error)


def test_localhost_falls_back_to_the_next_checked_address(
    monkeypatch: pytest.MonkeyPatch, server: _Server
) -> None:
    """`localhost` often answers `::1` first; Ollama listens on `127.0.0.1` by default."""
    _fake_dns(monkeypatch, {"localhost": [["::1", "127.0.0.1"]]})
    adapter = _adapter(f"http://localhost:{server.port}/v1")

    error = _run(lambda: adapter.complete("hi"))

    assert server.hosts == [f"localhost:{server.port}"], _chain(error)


def test_connection_to_another_host_is_refused_even_when_redirects_are_followed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from engine import safe_http
    from engine.integrations import openai_compat

    srv = _Server(redirect_to="http://paid.example/v1/chat/completions")
    try:
        calls = _fake_dns(monkeypatch, {"llm.test": [["127.0.0.1"]], "paid.example": [[_PUBLIC]]})
        client = openai_compat._pinned_http_client(
            "llm.test", lambda: safe_http.lookup_host("llm.test"), 1.0
        )
        with pytest.raises(ValueError, match="another host"):
            client.post(f"http://llm.test:{srv.port}/v1/x", follow_redirects=True)
        assert srv.hosts == [f"llm.test:{srv.port}"]
        assert calls["paid.example"] == 0
    finally:
        srv.close()


def test_pinning_fails_loudly_if_httpcore2_changes(monkeypatch: pytest.MonkeyPatch) -> None:
    """No silent fallback to an unpinned client after an httpx2/httpcore2 upgrade."""
    from types import SimpleNamespace

    import httpx2

    monkeypatch.setattr(httpx2, "HTTPTransport", lambda: SimpleNamespace(_pool=object()))
    with pytest.raises(RuntimeError, match="cannot pin"):
        _adapter("http://localhost:11434/v1")


def test_hung_hosts_do_not_starve_other_lookups(monkeypatch: pytest.MonkeyPatch) -> None:
    """One workspace's dead DNS name must not refuse every other workspace's calls."""
    from engine import safe_http

    monkeypatch.setattr(safe_http, "LOOKUP_TIMEOUT_SECONDS", 0.2, raising=False)
    release = threading.Event()
    calls: Counter[str] = Counter()

    def getaddrinfo(host: Any, port: Any, *_args: Any, **_kwargs: Any) -> list[Any]:
        calls[str(host)] += 1
        if str(host).startswith("dead"):
            release.wait(5)
            raise socket.gaierror(socket.EAI_NONAME, "not found")
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("10.0.0.7", port or 0))]

    monkeypatch.setattr(socket, "getaddrinfo", getaddrinfo)
    try:
        for i in range(6):
            assert safe_http.lookup_host(f"dead{i}.test") == ()
        workers = [
            threading.Thread(target=safe_http.lookup_host, args=("dead0.test",)) for _ in range(3)
        ]
        for worker in workers:
            worker.start()
        for worker in workers:
            worker.join()
        live = safe_http.lookup_host("ok.test")
    finally:
        release.set()

    assert live == ("10.0.0.7",)
    assert calls["dead0.test"] == 1  # one pending lookup per host


def test_failed_lookup_is_cached_briefly(monkeypatch: pytest.MonkeyPatch) -> None:
    from engine import safe_http

    calls: Counter[str] = Counter()

    def getaddrinfo(host: Any, *_args: Any, **_kwargs: Any) -> list[Any]:
        calls[str(host)] += 1
        raise socket.gaierror(socket.EAI_NONAME, "not found")

    monkeypatch.setattr(socket, "getaddrinfo", getaddrinfo)
    assert safe_http.lookup_host("nx.test") == ()
    assert safe_http.lookup_host("nx.test") == ()
    assert calls["nx.test"] == 1


@pytest.mark.parametrize(
    "ip",
    [
        "100.100.100.200",  # Alibaba Cloud metadata
        "192.0.0.192",  # Oracle Cloud metadata
        "fd20:ce::254",  # GCP IPv6 metadata (ULA)
        "64:ff9b::a9fe:a9fe",  # NAT64 169.254.169.254
        "2002:a9fe:a9fe::1",  # 6to4 169.254.169.254
    ],
)
def test_other_metadata_forms_are_never_local_or_allowed(ip: str) -> None:
    from engine import safe_http

    assert safe_http.is_forbidden_llm_ip(ip) is True
    assert safe_http.is_local_ip(ip) is False
