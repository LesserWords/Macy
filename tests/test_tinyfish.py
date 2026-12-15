"""Tests for M18-01 TinyFish search (TinySearch) and fetch (TinyFetch) plugins."""

from __future__ import annotations

import json
import uuid
from datetime import date
from decimal import Decimal
from typing import Any
from urllib.parse import parse_qs, urlsplit

import pytest
from pydantic import SecretStr

from engine.safe_http import SafeResponse

SEARCH_BODY = {
    "query": "varejo optico",
    "results": [
        {
            "position": 1,
            "site_name": "Sebrae",
            "title": "Como gerir o estoque de uma otica",
            "snippet": "Guia de gestao de estoque para pequenas oticas.",
            "url": "https://sebrae.com.br/sites/otica-estoque?utm_source=x",
            "date": "2026-11-20T10:00:00Z",
        },
        {
            "position": 2,
            "site_name": "Sebrae",
            "title": "Guia antigo",
            "snippet": "Publicado antes da janela.",
            "url": "https://sebrae.com.br/sites/guia-antigo",
            "date": "2026-01-02T10:00:00Z",
        },
        {"position": 3, "title": "Sem URL", "snippet": "x", "url": ""},
    ],
    "total_results": 3,
    "page": 0,
}


def _resp(status: int, body: Any, headers: dict[str, str] | None = None) -> SafeResponse:
    return SafeResponse(
        status_code=status,
        headers=headers or {"Content-Type": "application/json"},
        content=json.dumps(body).encode(),
    )


class _Recorder:
    def __init__(self, responses: list[SafeResponse]) -> None:
        self.responses = list(responses)
        self.calls: list[dict[str, Any]] = []

    def __call__(self, method: str, url: str, **kwargs: Any) -> SafeResponse:
        self.calls.append({"method": method, "url": url, **kwargs})
        return self.responses.pop(0)


@pytest.fixture
def patch_http(monkeypatch: pytest.MonkeyPatch) -> Any:
    def _install(responses: list[SafeResponse]) -> _Recorder:
        rec = _Recorder(responses)
        monkeypatch.setattr("engine.integrations.tinyfish.safe_request", rec)
        monkeypatch.setattr("engine.integrations.tinyfish.time.sleep", lambda _s: None)
        return rec

    return _install


def _search(**overrides: Any) -> Any:
    from engine.integrations.tinyfish import TinyFishNewsSearch

    settings = TinyFishNewsSearch.Settings(api_key=SecretStr("tf-test-key"), **overrides)
    return TinyFishNewsSearch(settings)


def test_tinyfish_plugins_are_discovered() -> None:
    from engine.integrations.ports import ExtractorPort, NewsSearchPort
    from engine.integrations.registry import discover_plugins
    from engine.integrations.tinyfish import TinyFishFetchExtractor, TinyFishNewsSearch

    assert discover_plugins("news_search")["news_search"]["tinyfish"] is TinyFishNewsSearch
    assert discover_plugins("extractor")["extractor"]["tinyfish_fetch"] is TinyFishFetchExtractor
    assert isinstance(_search(), NewsSearchPort)
    assert isinstance(TinyFishFetchExtractor(), ExtractorPort)


def test_site_search_maps_params_records_and_ledger(
    patch_http: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    rec = patch_http([_resp(200, SEARCH_BODY)])
    ledger: list[dict[str, Any]] = []
    monkeypatch.setattr(
        "engine.integrations.tinyfish.db.record_usage", lambda _c, **kw: ledger.append(kw)
    )
    ws = uuid.uuid4()
    adapter = _search(unit_cost_usd=Decimal("0.005"))

    records = adapter.search(
        "varejo optico",
        "pt-BR",
        "br",
        since=date(2026, 10, 1),
        domain="Sebrae.com.br",
        conn=object(),
        workspace_id=ws,
    )

    call = rec.calls[0]
    assert call["method"] == "GET"
    assert call["headers"]["X-API-Key"] == "tf-test-key"
    params = parse_qs(urlsplit(call["url"]).query)
    assert urlsplit(call["url"]).netloc == "api.search.tinyfish.ai"
    assert params["query"] == ["varejo optico"]
    assert params["include_domains"] == ["sebrae.com.br"]
    assert params["location"] == ["BR"]
    assert params["language"] == ["pt"]
    assert params["domain_type"] == ["web"]
    assert params["after_date"] == ["2026-10-01"]

    assert len(records) == 1
    first = records[0]
    assert first.headline == "Como gerir o estoque de uma otica"
    assert first.summary == "Guia de gestao de estoque para pequenas oticas."
    assert first.source == "Sebrae"
    assert first.canonical_url is not None
    assert "utm_" not in first.canonical_url
    assert first.published_at is not None

    assert ledger == [
        {
            "workspace_id": ws,
            "run_id": None,
            "stage": "research",
            "kind": "api",
            "vendor": "tinyfish",
            "model": "tinysearch",
            "units": Decimal("1.000"),
            "cost_usd": Decimal("0.005"),
            "latency_ms": ledger[0]["latency_ms"],
        }
    ]


def test_open_search_uses_news_and_english_locale(patch_http: Any) -> None:
    rec = patch_http([_resp(200, {"results": [], "total_results": 0, "page": 0})])
    assert _search().search("myopia control", "en-US", "us") == []
    params = parse_qs(urlsplit(rec.calls[0]["url"]).query)
    assert params["location"] == ["US"]
    assert params["language"] == ["en"]
    assert params["domain_type"] == ["news"]
    assert "include_domains" not in params
    assert "after_date" not in params


def test_unsupported_locale_makes_no_request(patch_http: Any) -> None:
    from engine.integrations.registry import UnsupportedLocale

    rec = patch_http([])
    with pytest.raises(UnsupportedLocale, match="fr-FR"):
        _search().search("optometry", "fr-FR", "fr")
    with pytest.raises(UnsupportedLocale, match="us"):
        _search().search("optometry", "pt-BR", "us")
    assert rec.calls == []


def test_empty_query_without_domain_is_refused(patch_http: Any) -> None:
    patch_http([])
    with pytest.raises(ValueError, match="query"):
        _search().search("  ", "pt-BR", "br")


def test_healthcheck_requires_key(monkeypatch: pytest.MonkeyPatch) -> None:
    from engine.integrations.tinyfish import TinyFishNewsSearch

    monkeypatch.delenv("TINYFISH_API_KEY", raising=False)
    with pytest.raises(ValueError, match="TinyFish API key"):
        TinyFishNewsSearch(TinyFishNewsSearch.Settings(api_key=SecretStr(" "))).healthcheck()
    _search().healthcheck()


@pytest.mark.parametrize(
    ("status", "body", "match"),
    [
        (401, {"error": {"code": "INVALID_API_KEY", "message": "bad"}}, "invalid or missing"),
        (402, {"error": {"code": "INSUFFICIENT_CREDITS", "message": "x"}}, "no credits"),
        (
            429,
            {
                "error": {
                    "code": "RATE_LIMIT_EXCEEDED",
                    "message": "x",
                    "details": {"reason": "free_allowance_exhausted", "window_seconds": 86400},
                }
            },
            "daily free allowance",
        ),
        (400, {"error": {"code": "INVALID_PARAM", "message": "x"}}, "HTTP 400"),
    ],
)
def test_errors_are_mapped_without_retry_or_secret(
    patch_http: Any, status: int, body: dict[str, Any], match: str
) -> None:
    from engine.integrations.tinyfish import TinyFishError

    rec = patch_http([_resp(status, body)])
    with pytest.raises(TinyFishError, match=match) as exc:
        _search().search("optometry", "pt-BR", "br")
    assert len(rec.calls) == 1
    assert "tf-test-key" not in str(exc.value)


@pytest.mark.parametrize("status", [429, 503])
def test_transient_errors_retry_once(patch_http: Any, status: int) -> None:
    rec = patch_http(
        [
            _resp(status, {"error": {"code": "BUSY"}}, {"Retry-After": "2"}),
            _resp(200, SEARCH_BODY),
        ]
    )
    assert len(_search().search("varejo optico", "pt-BR", "br")) == 2
    assert len(rec.calls) == 2


def test_transient_error_twice_fails(patch_http: Any) -> None:
    from engine.integrations.tinyfish import TinyFishError

    rec = patch_http([_resp(503, {}), _resp(503, {})])
    with pytest.raises(TinyFishError, match="HTTP 503"):
        _search().search("optometry", "pt-BR", "br")
    assert len(rec.calls) == 2


def _fetcher(**overrides: Any) -> Any:
    from engine.integrations.tinyfish import TinyFishFetchExtractor

    settings = TinyFishFetchExtractor.Settings(
        api_key=SecretStr("tf-test-key"), respect_robots_txt=False, **overrides
    )
    return TinyFishFetchExtractor(settings)


def test_fetch_maps_markdown_to_record(patch_http: Any) -> None:
    rec = patch_http(
        [
            _resp(
                200,
                {
                    "results": [
                        {
                            "url": "https://example.com/artigo",
                            "final_url": "https://example.com/artigo?utm_medium=x",
                            "title": "Pos-venda na otica",
                            "description": "Resumo",
                            "language": "pt",
                            "author": "Ana Souza",
                            "published_date": "2026-11-03",
                            "text": "# Pos-venda\n\nTexto principal do artigo.",
                            "format": "markdown",
                            "latency_ms": 900,
                        }
                    ],
                    "errors": [],
                },
            )
        ]
    )
    record = _fetcher().extract("https://example.com/artigo")

    call = rec.calls[0]
    assert call["method"] == "POST"
    assert urlsplit(call["url"]).netloc == "api.fetch.tinyfish.ai"
    assert call["json_data"]["urls"] == ["https://example.com/artigo"]
    assert call["json_data"]["format"] == "markdown"
    assert call["timeout"] >= 150
    assert record.headline == "Pos-venda na otica"
    assert record.url == "https://example.com/artigo"
    assert record.canonical_url == "https://example.com/artigo"
    assert record.published_at is not None
    assert record.raw is not None
    assert record.raw["fetch_status"] == "ok"
    assert record.raw["author"] == "Ana Souza"
    assert "Texto principal" in record.raw["extracted_text"]
    assert record.summary.startswith("# Pos-venda")


def test_fetch_per_url_error_becomes_status_record(patch_http: Any) -> None:
    patch_http(
        [
            _resp(
                200,
                {
                    "results": [],
                    "errors": [{"url": "https://example.com/x", "error": "bot_blocked"}],
                    "request_id": "req_1",
                },
            )
        ]
    )
    record = _fetcher().extract("https://example.com/x")
    assert record.raw is not None
    assert record.raw["fetch_status"] == "bot_blocked"
    assert record.raw["extracted_text"] is None


def test_fetch_account_errors_raise(patch_http: Any) -> None:
    from engine.integrations.tinyfish import TinyFishError

    patch_http([_resp(402, {"error": {"code": "INSUFFICIENT_CREDITS"}})])
    with pytest.raises(TinyFishError, match="no credits"):
        _fetcher().extract("https://example.com/x")


def test_fetch_respects_robots_txt(patch_http: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    from engine.integrations.tinyfish import TinyFishFetchExtractor

    rec = patch_http([])
    monkeypatch.setattr(
        "engine.integrations.tinyfish.check_robots_allowed", lambda *_a, **_k: False
    )
    adapter = TinyFishFetchExtractor(
        TinyFishFetchExtractor.Settings(api_key=SecretStr("tf-test-key"))
    )
    record = adapter.extract("https://example.com/private")
    assert record.raw is not None
    assert record.raw["fetch_status"] == "blocked"
    assert rec.calls == []


def test_fetch_with_given_html_parses_locally(patch_http: Any) -> None:
    rec = patch_http([])
    record = _fetcher().extract(
        "https://example.com/a", html="<html><body><p>Texto local do artigo.</p></body></html>"
    )
    assert record.url == "https://example.com/a"
    assert rec.calls == []


def test_pro_cloud_preset_binds_tinyfish() -> None:
    from engine.integrations.presets import INTEGRATION_PRESETS
    from engine.integrations.registry import discover_plugins

    assert INTEGRATION_PRESETS["pro_cloud"]["ports"]["news_search"] == "tinyfish"
    assert "brave" in discover_plugins("news_search")["news_search"]


@pytest.mark.eval
def test_tinyfish_live_smoke() -> None:
    """Live smoke against TinyFish; needs TINYFISH_API_KEY (free Hobby allowance)."""
    import os

    from engine.integrations.tinyfish import TinyFishFetchExtractor, TinyFishNewsSearch

    if not os.environ.get("TINYFISH_API_KEY"):
        pytest.skip("TINYFISH_API_KEY not set")
    records = TinyFishNewsSearch().search(
        "gestao de estoque", "pt-BR", "br", domain="sebrae.com.br"
    )
    assert records
    assert all("sebrae.com.br" in (r.canonical_url or "") for r in records)
    page = TinyFishFetchExtractor().extract(records[0].url)
    assert page.raw is not None
    assert page.raw["fetch_status"] in {"ok", "blocked", "bot_blocked"}


def test_odd_payloads_degrade_safely(patch_http: Any) -> None:
    body = {
        "results": [
            {"title": "Sem data", "snippet": "a", "url": "https://example.com/a"},
            {"title": "Data ruim", "snippet": "b", "url": "https://example.com/b", "date": "ontem"},
        ]
    }
    rec = patch_http(
        [
            SafeResponse(status_code=503, headers={"Retry-After": "soon"}, content=b"busy"),
            _resp(200, body),
        ]
    )
    records = _search().search("varejo", "pt-BR", "br")
    assert [r.headline for r in records] == ["Sem data", "Data ruim"]
    assert len(rec.calls) == 2
