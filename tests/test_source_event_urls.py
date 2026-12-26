"""A credential in a stored URL never reaches an event, a run error, a log line or a report."""

from __future__ import annotations

import argparse
import contextlib
import importlib
import json
import logging
import socket
import subprocess
import sys
import threading
import urllib.request
import uuid
from collections.abc import Callable
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from typing import Any, Literal
from unittest.mock import MagicMock

import httpx
import httpx2
import psycopg
import pytest
import sentry_sdk
from cryptography.fernet import Fernet
from mcp.server.mcpserver import MCPServer
from pydantic import create_model

from engine import (
    cli,
    db,
    observability,
    onboarding,
    pipeline,
    research,
    safe_http,
    services,
    sitemap,
)
from engine.api.errors import PlainAPIError
from engine.audit import audit_url
from engine.audit.links import extract_links
from engine.contracts import (
    PublishError,
    PublishRequest,
    ResearchRecord,
    resolve_research_profile,
)
from engine.crawl import crawler
from engine.integrations import openai_compat
from engine.integrations.config import set_workspace_integration
from engine.integrations.fakes import FakeExtractor, FakeFeedSource, FakeLLM, FakeNewsSearch
from engine.integrations.markdown_export import MarkdownExportPublisher
from engine.integrations.rss import RSSFeedSource
from engine.integrations.trafilatura_extractor import _MetadataAndLinkParser
from engine.monitors.runner import check_tls_days_left, run_route_monitor
from engine.safe_http import SafeResponse
from tests import test_m16_01_admin_api as admin_api
from tests.test_evaluator import _seed_draft_bundle
from tests.test_issues_276_278 import SOURCES, _source_body
from tests.test_m16_01_admin_api import _client, _login
from tests.test_pipeline import (
    _make_pipeline_run,
    _seed_test_feed_source,
    _setup_test_workspace_and_campaign,
)
from tests.test_publishing import _sample_draft, _seed_pass_draft_bed

brief = importlib.import_module("engine.strategy.brief")  # the package exports a function `brief`
team = admin_api.team
FEED = "https://optics.example.com/feed.xml"
RSS = b'<rss version="2.0"><channel><title>Optics</title></channel></rss>'
# Not inside a test: a report quotes the source lines around the call.
KEYED_PATH = "/PATHTOKEN.xml?q=QUERYTOKEN"
SECRETS = ("PASSTOKEN", "QUERYTOKEN", "PATHTOKEN", "feed-user")
# Python refuses this host with an error that repeats the user part.
BAD_HOST = "https://feed-user:PASSTOKEN\u2100@h.example.com/a"
AI_ADDRESS_REFUSED = (
    "Unsafe or invalid http/https URL: the AI app address has no http:// or https://, a malformed "
    "host or port, or an '@' after the host name. An admin must save the app again with a "
    "corrected address (write '@' as '%40')."
)


def _no_dns(*args: object, **kwargs: object) -> Any:
    raise socket.gaierror("Name or service not known")


def _body(ws: uuid.UUID, **extra: Any) -> dict[str, Any]:
    return _source_body(str(ws), **{"fetch_mode": "feed", "feed_url": FEED, **extra})


def _payloads(conn: psycopg.Connection[Any], ws: uuid.UUID, source_id: str) -> list[dict[str, Any]]:
    rows = db.list_events(conn, workspace_id=ws, event_type="settings.changed")
    return [r["payload"] for r in rows if str(r["entity_id"]) == source_id]


def _create_and_edit(
    team: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
    created: dict[str, Any],
    edited: dict[str, Any],
) -> str:
    ws = team["workspace_id"]
    feed = SafeResponse(status_code=200, headers={}, content=RSS)
    monkeypatch.setattr("engine.safe_http.safe_request", lambda *a, **k: feed)
    with _client(monkeypatch) as client:
        hdrs = _login(client, team["admin_email"])
        made = client.post(SOURCES, json=_body(ws, **created), headers=hdrs)
        assert made.status_code == 201, made.text
        source_id = str(made.json()["source"]["id"])
        again = client.post(SOURCES, json=_body(ws, source_id=source_id, **edited), headers=hdrs)
        assert again.status_code == 201, again.text
    return source_id


@pytest.mark.parametrize(
    "secret_url",
    [
        "https://feed-user:PASSTOKEN@optics.example.com:8443/PATHTOKEN.xml",
        "https://optics.example.com:8443/PATHTOKEN.xml?key=QUERYTOKEN",
    ],
)
def test_source_events_hold_no_url_credential(
    team: dict[str, Any],
    db_conn: psycopg.Connection[Any],
    monkeypatch: pytest.MonkeyPatch,
    secret_url: str,
) -> None:
    both = {"url": secret_url, "feed_url": secret_url}
    source_id = _create_and_edit(team, monkeypatch, both, {**both, "name": "Optics daily"})
    payloads = _payloads(db_conn, team["workspace_id"], source_id)
    assert len(payloads) == 2
    text = json.dumps(payloads)
    assert [s for s in SECRETS if s in text] == []
    for payload in payloads:
        assert payload["after"]["url"] == "https://optics.example.com:8443"
        assert payload["after"]["feed_url"] == "https://optics.example.com:8443"
    row = db.get_source(db_conn, workspace_id=team["workspace_id"], source_id=uuid.UUID(source_id))
    assert row is not None
    assert (row["url"], row["feed_url"]) == (secret_url, secret_url)


@pytest.mark.parametrize(
    ("edit", "expected"),
    [
        ({"url": "https://optics.example.com/?key=QUERYTOKEN"}, (True, False)),
        ({"feed_url": f"{FEED}?key=QUERYTOKEN"}, (False, True)),
        ({"feed_url": "https://optics.example.com/PATHTOKEN.xml"}, (False, True)),
        ({"feed_url": "https://feed-user:PASSTOKEN@optics.example.com/feed.xml"}, (False, True)),
        ({"name": "Optics daily"}, (False, False)),
        ({"fetch_mode": "site_search"}, (False, True)),
    ],
)
def test_url_only_change_stays_visible(
    team: dict[str, Any],
    db_conn: psycopg.Connection[Any],
    monkeypatch: pytest.MonkeyPatch,
    edit: dict[str, Any],
    expected: tuple[bool, bool],
) -> None:
    source_id = _create_and_edit(team, monkeypatch, {}, edit)
    payloads = _payloads(db_conn, team["workspace_id"], source_id)
    flags = {
        p["before"] is None: (p.get("url_changed"), p.get("feed_url_changed")) for p in payloads
    }
    assert flags == {True: (True, True), False: expected}


def test_switching_a_source_off_masks_its_urls(
    team: dict[str, Any], db_conn: psycopg.Connection[Any]
) -> None:
    ws = team["workspace_id"]
    source = _seed_test_feed_source(
        db_conn, workspace_id=ws, feed_url="https://feed-user:PASSTOKEN@optics.example.com/f.xml"
    )
    services.set_source_enabled(
        db_conn, workspace_id=ws, user_id=team["admin"], source_id=source["id"], enabled=False
    )
    [payload] = _payloads(db_conn, ws, str(source["id"]))
    assert [payload[k]["feed_url"] for k in ("before", "after")] == [
        "https://optics.example.com"
    ] * 2
    assert [payload[k]["enabled"] for k in ("before", "after")] == [True, False]
    assert (payload.get("url_changed"), payload.get("feed_url_changed")) == (False, False)


@pytest.mark.parametrize(
    "stored",
    [
        "https://[PATHTOKEN/feed.xml",
        "https:///PATHTOKEN/feed.xml",
        "https://feed-user:PASS/TOKEN@optics.example.com/",
        "https://feed-user:12345/TOKEN@optics.example.com/",
        "https://PASSTOKEN/x@optics.example.com/",
        "https://me@corp.example.com:PASSTOKEN/x@optics.example.com/f",
        "https://optics.example.com:PASSTOKEN/f",
        "https://PASS.TOKEN/x@optics.example.com/f",
        "https://feed\t-user:12345/PASSTOKEN@optics.example.com/",
    ],
)
def test_unparsable_stored_url_is_audited_without_its_text(
    team: dict[str, Any], db_conn: psycopg.Connection[Any], stored: str
) -> None:
    ws = team["workspace_id"]
    source = _seed_test_feed_source(db_conn, workspace_id=ws, feed_url=stored)
    services.set_source_enabled(
        db_conn, workspace_id=ws, user_id=team["admin"], source_id=source["id"], enabled=False
    )
    [payload] = _payloads(db_conn, ws, str(source["id"]))
    assert payload["after"]["feed_url"] == "hidden address"
    assert payload["after"]["domain"] == "opticalnews.example.com"


@pytest.mark.parametrize(
    "feed_url",
    [
        "https://optics.example.com/PATHTOKEN.xml?key=QUERYTOKEN",
        "https://feed-user:PASSTOKEN@optics.example.com/feed.xml",
        "https://feed-user:PASSTOKEN@/feed.xml",
        "https://feed-user:PASSTOKEN\u2100@optics.example.com/feed.xml",
        "https://feed-user:12345/TOKEN@optics.example.com/feed.xml",
        "https://feed-user.invalid:12345/TOKEN@optics.example.com/feed.xml",
    ],
    ids=["refused", "user-part", "no-host", "bad-characters", "slash-in-password", "dotted-user"],
)
def test_failed_feed_leaves_no_credential_in_run_or_log(
    db_conn: psycopg.Connection[Any],
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    feed_url: str,
) -> None:
    if "key=" in feed_url:
        denied = SafeResponse(status_code=403, headers={}, content=b"")
        monkeypatch.setattr("engine.integrations.rss.safe_request", lambda *a, **k: denied)
    monkeypatch.setattr("socket.getaddrinfo", _no_dns)
    if "PASSTOKEN@o" in feed_url:  # gets past the host check, then fails before any connection
        monkeypatch.setattr("engine.safe_http.resolve_and_validate_host", lambda host: None)
    # Shared sources that other tests leave behind would join the run and could succeed.
    listed = db.list_sources
    monkeypatch.setattr(
        db,
        "list_sources",
        lambda conn, *, workspace_id, **_: listed(
            conn, workspace_id=workspace_id, include_shared=False
        ),
    )
    ws, user_id, campaign_id = _setup_test_workspace_and_campaign(db_conn)
    _seed_test_feed_source(db_conn, workspace_id=ws, feed_url=feed_url)
    run_id = _make_pipeline_run(db_conn, workspace_id=ws, campaign_id=campaign_id, user_id=user_id)
    with caplog.at_level(logging.DEBUG):
        run = pipeline.execute_run(db_conn, run_id, workspace_id=ws, feed_adapter=RSSFeedSource())
    assert run["status"] == "failed"
    events = db.list_events(db_conn, workspace_id=ws, event_type="run.failed")
    assert len(events) == 1
    assert events[0]["payload"]["error"]
    text = json.dumps([events[0]["payload"], run["error"]]) + caplog.text
    assert [s for s in SECRETS if s in text] == []
    assert "opticalnews.example.com" in caplog.text
    # Sources can share one feed host, so the error names the source too.
    assert str(run["error"]["message"]).startswith("opticalnews.example.com: ")


@pytest.mark.parametrize(
    "fetch",
    [
        lambda url: RSSFeedSource().fetch_feed(url),
        sitemap.fetch_sitemap_articles,
        onboarding.extract_site_seed,
    ],
    ids=["feed", "sitemap", "onboarding"],
)
def test_error_report_holds_no_url_credential(
    monkeypatch: pytest.MonkeyPatch, fetch: Callable[[str], Any]
) -> None:
    """The real SDK options, integrations and HTTP client, against a local server that refuses."""

    class Refuse(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            self.send_response(403)
            self.end_headers()

        def log_message(self, *args: object) -> None:
            del args

    monkeypatch.setattr("sys.argv", ["macy", "import-sitemap", f"https://x.example{KEYED_PATH}"])
    options: dict[str, Any] = {}
    monkeypatch.setattr("sentry_sdk.init", lambda **kwargs: options.update(kwargs))
    assert observability.init_sentry("https://public@sentry.example.com/1") is True
    monkeypatch.setattr("engine.safe_http.resolve_and_validate_host", lambda host: None)
    reports: list[Any] = []

    def _record(event: Any, hint: Any) -> None:
        reports.append(options["before_send"](event, hint))

    client = sentry_sdk.Client(**{**options, "before_send": _record})
    server = HTTPServer(("127.0.0.1", 0), Refuse)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        with sentry_sdk.scope.use_isolation_scope(sentry_sdk.Scope(client=client)):
            sentry_sdk.add_breadcrumb(category="stage", message="research")
            try:
                try:
                    fetch(f"http://127.0.0.1:{server.server_port}{KEYED_PATH}")
                except (ValueError, RuntimeError) as exc:
                    # As the sitemap route does: the SDK reports a 5xx with its cause.
                    raise PlainAPIError(
                        status_code=502, code="X", user_message="No.", recovery_hint="Retry."
                    ) from exc
            except PlainAPIError as exc:
                sentry_sdk.capture_exception(exc)
    finally:
        server.shutdown()
        server.server_close()
        client.close()
    assert len(reports) == 1
    text = json.dumps(reports, default=str)
    assert "HTTP 403" in text
    assert '"category": "stage"' in text
    assert [s for s in SECRETS if s in text] == []
    assert '"vars"' not in text
    assert options["data_collection"]["http_bodies"] == []
    assert options["data_collection"]["stack_frame_variables"] is False


@pytest.mark.parametrize(
    ("port", "plugin", "key"),
    [("publisher", "http_webhook", "endpoint_url"), ("news_search", "gnews_rss", "base_url")],
)
def test_app_events_and_webhook_bodies_hold_no_url_credential(  # noqa: PLR0913
    team: dict[str, Any],
    db_conn: psycopg.Connection[Any],
    monkeypatch: pytest.MonkeyPatch,
    port: str,
    plugin: str,
    key: str,
) -> None:
    ws = team["workspace_id"]
    encryption_key = Fernet.generate_key().decode()
    monkeypatch.setenv("APP_ENCRYPTION_KEY", encryption_key)
    monkeypatch.setattr("engine.safe_http.resolve_and_validate_host", lambda host: None)
    services.save_subscription(
        workspace_id=ws,
        user_id=team["admin"],
        url="https://receiver.example.com/in",
        event_types=["settings.changed"],
    )
    urls = [
        "https://hooks.example.com:8443/PATHTOKEN",
        "https://hooks.example.com:8443/PATHTOKEN?key=QUERYTOKEN",
    ]
    with _client(monkeypatch) as client:
        hdrs = _login(client, team["admin_email"])
        for url in urls:
            body = {"workspace_id": str(ws), "plugin": plugin, "settings": {key: url}}
            saved = client.put(f"/api/v1/admin/integrations/{port}", json=body, headers=hdrs)
            assert saved.status_code == 200, saved.text
    _create_and_edit(team, monkeypatch, {"url": urls[1], "feed_url": urls[1]}, {"url": urls[0]})

    sent: list[dict[str, Any]] = []

    def _receive(method: str, url: str, **kwargs: Any) -> SafeResponse:
        sent.append(json.loads(kwargs["data"]))
        return SafeResponse(status_code=200, headers={}, content=b"")

    monkeypatch.setattr("engine.safe_http.safe_request", _receive)
    services.deliver_webhooks(workspace_id=ws, batch_size=50)
    rows = db.list_events(db_conn, workspace_id=ws, event_type="settings.changed")
    assert [s for s in SECRETS if s in json.dumps([r["payload"] for r in rows])] == []
    assert [s for s in SECRETS if s in json.dumps(sent)] == []
    assert (
        len([b for b in sent if "feed_url_changed" in b["data"]]) == 2
    )  # the source create and edit
    apps = [b["data"] for b in sent if (b["data"].get("after") or {}).get("port") == port]
    assert [a["after"]["settings"][key] for a in apps] == ["https://hooks.example.com:8443"] * 2
    [edit] = [a for a in apps if a["before"] is not None]
    assert edit.get("settings_changed") == [key]
    row = db.get_workspace_integration(db_conn, workspace_id=ws, port=port)
    assert row is not None
    assert row["settings"][key] == urls[1]


def test_sitemap_logs_and_errors_name_no_path(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    root = "https://optics.example.com/PATHTOKEN.xml?key=QUERYTOKEN"
    good = "https://optics.example.com/good.xml"
    space = 'xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"'
    pages = {
        root: f"<sitemapindex {space}><sitemap><loc>{root}&amp;n=1</loc></sitemap>"
        f"<sitemap><loc>{good}</loc></sitemap></sitemapindex>",
        good: f"<urlset {space}><url><loc>{root}&amp;post=1</loc></url></urlset>",
    }

    def _get(method: str, url: str, **kwargs: Any) -> SafeResponse:
        if url.endswith("post=1"):
            raise OSError("connection reset")
        body = pages.get(url, "not xml")
        return SafeResponse(status_code=200, headers={}, content=body.encode())

    monkeypatch.setattr("engine.safe_http.resolve_and_validate_host", lambda host: None)
    monkeypatch.setattr("engine.safe_http.safe_request", _get)
    with caplog.at_level(logging.DEBUG):
        assert len(sitemap.fetch_sitemap_articles(root, fetch_titles=True)) == 1
    assert "Failed to expand sub-sitemap https://optics.example.com:" in caplog.text
    assert "Could not fetch page title for https://optics.example.com," in caplog.text
    assert [s for s in SECRETS if s in caplog.text] == []


@pytest.mark.parametrize(
    "url",
    [
        "feed-user:PASSTOKEN@optics.example.com/feed.xml",
        "https://feed\t-user:12345/PASSTOKEN@optics.example.com/",
        "https://feed\n-user:12345/PASSTOKEN@optics.example.com/",
    ],
    ids=["no-scheme", "tab", "newline"],
)
def test_refused_url_is_not_repeated(monkeypatch: pytest.MonkeyPatch, url: str) -> None:
    monkeypatch.setattr("socket.getaddrinfo", _no_dns)
    with pytest.raises(safe_http.SafeHTTPError) as refused:
        safe_http.validate_safe_url(url)
    assert [s for s in SECRETS if s in str(refused.value)] == []
    with pytest.raises(ValueError, match="Unsafe site URL") as seed:
        onboarding.extract_site_seed(url)
    assert [s for s in SECRETS if s in str(seed.value)] == []


def test_redirect_check_compares_hosts_without_credentials(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    built: list[Any] = []

    class _Opener:
        def open(self, req: Any, timeout: float) -> None:
            del req, timeout

    def _build(handler: Any) -> _Opener:
        built.append(handler)
        return _Opener()

    monkeypatch.setattr("urllib.request.build_opener", _build)
    req = urllib.request.Request("https://feed-user:PASSTOKEN@optics.example.com/")  # noqa: S310
    safe_http._execute_request(req, timeout=1.0, is_production=True)
    assert built[0].initial_host == "optics.example.com"


def test_saved_app_event_masks_sensitive_values(
    team: dict[str, Any], db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    fields: dict[str, Any] = {
        "region": (str, ""),
        "private_key_name": (Literal["", "sample value"], ""),
        "max_tokens": (int, 5),
    }
    members = {"Settings": create_model("Settings", **fields)}
    monkeypatch.setattr(services, "get_plugin", lambda port, name: type("Plugin", (), members))
    services.save_integration(
        db_conn,
        workspace_id=team["workspace_id"],
        user_id=team["admin"],
        port="publisher",
        plugin="sample",
        settings={"region": "eu", "private_key_name": "sample value"},
    )
    [event] = db.list_events(
        db_conn, workspace_id=team["workspace_id"], event_type="settings.changed"
    )
    assert event["payload"]["after"]["settings"] == {
        "region": "eu",
        "private_key_name": "hidden",
        "max_tokens": 5,
    }


@pytest.mark.parametrize(
    ("status", "content"), [(0, b""), (404, b""), (200, b"not xml"), (200, b"<html/>")]
)
def test_refused_feed_is_named_by_its_origin(
    monkeypatch: pytest.MonkeyPatch, status: int, content: bytes
) -> None:
    def _answer(method: str, url: str) -> SafeResponse:
        if not status:
            raise OSError("no route")
        return SafeResponse(status_code=status, headers={}, content=content)

    monkeypatch.setattr("engine.safe_http.safe_request", _answer)
    with pytest.raises(ValueError, match="'https://h.example.com") as refused:
        services._validate_and_fetch_feed("https://h.example.com" + KEYED_PATH, should_fetch=True)
    assert [s for s in SECRETS if s in str(refused.value)] == []


@pytest.mark.parametrize(
    "url",
    [
        "h.example.com" + KEYED_PATH,
        "https://feed-user:PASS/TOKEN@h.example.com/v1",
        "https://h.example.com/v1?user=a@b.example.com",
    ],
)
def test_refused_ai_app_address_is_not_repeated(url: str) -> None:
    text = ""
    try:
        openai_compat.validate_llm_base_url(url)
    except ValueError as exc:
        text = str(exc)
    assert text == AI_ADDRESS_REFUSED


@pytest.mark.parametrize("password", ["PASS/TOKEN", "12345/TOKEN"], ids=["no-port", "port"])
def test_stored_ai_app_address_that_does_not_parse_is_not_repeated(
    monkeypatch: pytest.MonkeyPatch, password: str
) -> None:
    monkeypatch.setattr("socket.getaddrinfo", _no_dns)
    llm = openai_compat.UniversalOpenAILLM
    text = ""
    try:
        llm(llm.Settings(base_url=f"https://feed-user:{password}@h.example.com/v1"))
    except Exception as exc:
        text = str(exc)
    assert text == AI_ADDRESS_REFUSED


def _save_ai_app(
    conn: psycopg.Connection[Any], ws: uuid.UUID, user_id: uuid.UUID, base_url: str
) -> None:
    """A row from before the check: `save_integration` refuses this address now."""
    set_workspace_integration(
        conn,
        workspace_id=ws,
        port="llm",
        plugin="openai_compat",
        settings={"base_url": base_url, "unit_cost_usd": "0.01"},
        secrets={"api_key": "sample"},
        updated_by=user_id,
    )


@pytest.mark.parametrize(
    "base_url",
    ["https://h.example.com/PATHTOKEN@v1", "https://feed-user:PASS/TOKEN@h.example.com/v1"],
    ids=["path", "password"],
)
def test_run_with_a_refused_ai_app_address_fails_and_frees_the_campaign(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch, base_url: str
) -> None:
    monkeypatch.setenv("APP_ENCRYPTION_KEY", Fernet.generate_key().decode())
    ws, user_id, campaign_id = _setup_test_workspace_and_campaign(db_conn)
    _save_ai_app(db_conn, ws, user_id, base_url)
    ids: dict[str, Any] = {"workspace_id": ws, "campaign_id": campaign_id, "user_id": user_id}
    adapters: dict[str, Any] = {
        "feed_adapter": FakeFeedSource(),
        "news_search_adapter": FakeNewsSearch(),
        "extractor_adapter": FakeExtractor(),
    }
    run_id = _make_pipeline_run(db_conn, **ids)
    with contextlib.suppress(ValueError):
        pipeline.execute_run(db_conn, run_id, workspace_id=ws, **adapters)
    run = db.get_run(db_conn, workspace_id=ws, run_id=run_id)
    assert run is not None
    assert run["status"] == "failed"
    assert run["error"] == {"message": AI_ADDRESS_REFUSED}
    [event] = db.list_events(db_conn, workspace_id=ws, event_type="run.failed")
    assert event["payload"]["error"] == AI_ADDRESS_REFUSED
    following = pipeline.execute_run(
        db_conn,
        _make_pipeline_run(db_conn, **ids),
        workspace_id=ws,
        llm_adapter=FakeLLM(),
        **adapters,
    )
    assert following["status"] == "completed"


def test_check_with_a_refused_ai_app_address_leaves_the_draft_open(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("APP_ENCRYPTION_KEY", Fernet.generate_key().decode())
    bundle = _seed_draft_bundle(db_conn)
    ws, user_id = bundle["workspace_id"], bundle["user_id"]
    draft_id = uuid.UUID(str(bundle["draft_row"]["id"]))
    _save_ai_app(db_conn, ws, user_id, "https://h.example.com/PATHTOKEN@v1")
    text = ""
    try:
        services.evaluate_draft(db_conn, workspace_id=ws, draft_id=draft_id, user_id=user_id)
    except ValueError as exc:
        text = str(exc)
    assert text == AI_ADDRESS_REFUSED
    draft = db.get_draft(db_conn, workspace_id=ws, draft_id=draft_id)
    assert draft is not None
    assert draft["status"] == "draft"


def _refused(call: Callable[..., Any], *args: Any, **kwargs: Any) -> str:
    try:
        call(*args, **kwargs)
    except (ValueError, safe_http.SafeHTTPError) as exc:
        return str(exc)
    return ""


def test_research_from_a_chat_with_a_refused_ai_app_address_frees_the_campaign(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("APP_ENCRYPTION_KEY", Fernet.generate_key().decode())
    ws, user_id, _campaign = _setup_test_workspace_and_campaign(db_conn)
    _save_ai_app(db_conn, ws, user_id, "https://h.example.com/PATHTOKEN@v1")
    ids: dict[str, Any] = {"workspace_id": ws, "user_id": user_id}
    assert _refused(services.run_mcp_research, db_conn, **ids) == AI_ADDRESS_REFUSED
    [run] = db.list_runs(db_conn, workspace_id=ws)
    assert run["status"] == "failed"
    [event] = db.list_events(db_conn, workspace_id=ws, event_type="run.failed")
    assert event["payload"]["error"] == AI_ADDRESS_REFUSED
    following = services.run_mcp_research(db_conn, llm_adapter=FakeLLM(), **ids)
    assert following["run_id"] != run["id"]


def test_scoring_from_a_chat_with_a_refused_ai_app_address_ends_the_run(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("APP_ENCRYPTION_KEY", Fernet.generate_key().decode())
    ws, user_id, _campaign = _setup_test_workspace_and_campaign(db_conn)
    ids: dict[str, Any] = {"workspace_id": ws, "user_id": user_id}
    run_id = services.run_mcp_research(db_conn, offline=True, **ids)["run_id"]
    _save_ai_app(db_conn, ws, user_id, "https://h.example.com/PATHTOKEN@v1")
    assert _refused(services.score_mcp_topics, db_conn, **ids) == AI_ADDRESS_REFUSED
    run = db.get_run(db_conn, workspace_id=ws, run_id=run_id)
    assert run is not None
    assert run["status"] == "failed"
    assert len(db.list_events(db_conn, workspace_id=ws, event_type="run.failed")) == 1


def test_import_with_a_refused_ai_app_address_writes_nothing(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("APP_ENCRYPTION_KEY", Fernet.generate_key().decode())
    bundle = _seed_draft_bundle(db_conn)
    ws, user_id = bundle["workspace_id"], bundle["user_id"]
    _save_ai_app(db_conn, ws, user_id, "https://h.example.com/PATHTOKEN@v1")

    def _stored() -> tuple[int, int]:
        drafts = db.list_drafts(db_conn, workspace_id=ws)
        return len(drafts), len(db.list_runs(db_conn, workspace_id=ws))

    before = _stored()
    text = _refused(
        services.import_external_draft,
        db_conn,
        workspace_id=ws,
        user_id=user_id,
        markdown_text="# Lenses\n\nA short text about lenses.",
        deterministic_only=False,
    )
    assert text == AI_ADDRESS_REFUSED
    assert _stored() == before


def test_source_domain_that_is_an_address_is_not_repeated() -> None:
    with pytest.raises(ValueError, match="Invalid or missing source domain") as refused:
        services._validate_source_domain("https://h.example.com" + KEYED_PATH)
    assert [s for s in SECRETS if s.lower() in str(refused.value).lower()] == []


def test_source_address_that_is_no_url_is_not_repeated() -> None:
    with pytest.raises(ValueError, match="valid http") as refused:
        services._validate_source_url("h.example.com" + KEYED_PATH)
    assert [s for s in SECRETS if s in str(refused.value)] == []


@pytest.mark.parametrize(
    ("setting", "shown"),
    [
        ({"endpoint": "https://h.example.com/PATHTOKEN"}, {"endpoint": "https://h.example.com"}),
        (
            {"routes": {"main": "https://h.example.com/PATHTOKEN", "api_key": "PASSTOKEN"}},
            {"routes": {"main": "https://h.example.com", "api_key": "hidden"}},
        ),
        ({"mirrors": ["https://h.example.com/PATHTOKEN"]}, {"mirrors": ["https://h.example.com"]}),
        ({"credentials": {"id": "PASSTOKEN"}}, {"credentials": "hidden"}),
    ],
    ids=["text", "dict", "list", "secret-dict"],
)
def test_app_address_under_any_name_is_masked(
    setting: dict[str, Any], shown: dict[str, Any]
) -> None:
    row = {"port": "p", "plugin": "x", "settings": setting}
    assert services._integration_snapshot(row, {})["settings"] == shown


# Settings that events show as they are. Before you add a name, make sure that it can never hold
# a credential or an address with one.
SHOWN_IN_EVENTS = {
    "api_login",
    "auth_mode",
    "client_id",
    "data_policy",
    "dataforseo_login",
    "default_mode",
    "default_model",
    "default_response",
    "export_dir",
    "model_name",
    "models_by_stage",
    "platform_name",
    "providers",
    "user_agent",
}


def test_each_plugin_setting_shown_in_events_is_reviewed() -> None:
    plugins = [p for port in services.list_port_plugins().values() for p in port]
    names = {
        f["name"]
        for plugin in plugins
        for f in plugin["fields"]
        if not f["is_secret"] and f["field_type"] not in ("integer", "number", "boolean")
    }
    row = {"port": "p", "plugin": "x", "settings": dict.fromkeys(names, "free text")}
    events = services._integration_snapshot(row, {})["settings"]
    assert {name for name, value in events.items() if value == "free text"} == SHOWN_IN_EVENTS


@pytest.mark.parametrize("cut", ["\\", ";", "&", ",", " ", "|", "=", "%2F"])
def test_text_behind_the_host_is_hidden(monkeypatch: pytest.MonkeyPatch, cut: str) -> None:
    settings = {"endpoint_url": f"https://h.example.com{cut}PATHTOKEN"}
    row = {"port": "p", "plugin": "x", "settings": settings}
    shown = services._integration_snapshot(row, {})["settings"]
    assert shown == {"endpoint_url": "hidden address"}
    monkeypatch.setattr("socket.getaddrinfo", _no_dns)
    with pytest.raises(safe_http.UnsafeURLError) as refused:
        safe_http.validate_safe_url(settings["endpoint_url"])
    assert "pathtoken" not in str(refused.value).lower()


def test_address_with_a_non_ascii_host_stays_visible() -> None:
    row = {"port": "p", "plugin": "x", "settings": {"site": "https://ótica.example.com:8443/x"}}
    shown = services._integration_snapshot(row, {})["settings"]
    assert shown == {"site": "https://ótica.example.com:8443"}


def test_same_host_redirect_works_for_an_ipv6_address(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("engine.safe_http.resolve_and_validate_host", lambda host: None)
    handler = safe_http.SafeRedirectHandler(initial_host="2001:db8::1", is_production=True)
    req = urllib.request.Request("https://[2001:db8::1]/old")  # noqa: S310
    try:
        moved = handler.redirect_request(req, None, 302, "Found", {}, "/new")
    except safe_http.CrossHostRedirectError:
        moved = None
    assert moved is not None
    assert moved.full_url == "https://[2001:db8::1]/new"


def test_broken_sitemap_names_no_path(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("engine.safe_http.resolve_and_validate_host", lambda host: None)
    page = SafeResponse(status_code=200, headers={}, content=b"not xml")
    monkeypatch.setattr("engine.safe_http.safe_request", lambda *args, **kwargs: page)
    with pytest.raises(ValueError, match="Invalid sitemap XML at https://h.example.com:") as err:
        sitemap.fetch_sitemap_articles("https://h.example.com/PATHTOKEN.xml?key=QUERYTOKEN")
    assert [s for s in SECRETS if s in str(err.value)] == []


def test_address_with_credentials_says_they_are_not_supported(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("engine.safe_http.resolve_and_validate_host", lambda host: None)
    with pytest.raises(safe_http.UnsafeURLError, match="password in it is not supported") as err:
        safe_http.safe_request("GET", "https://feed-user:PASSTOKEN@h.example.com/")
    assert [s for s in SECRETS if s in str(err.value)] == []


def test_cli_tags_reports_with_the_command_name_only(monkeypatch: pytest.MonkeyPatch) -> None:
    tags: dict[str, str] = {}
    monkeypatch.setattr("sentry_sdk.set_tag", tags.__setitem__)
    monkeypatch.setattr("engine.observability.ensure_sentry_initialized", lambda: False)
    ids = ["--workspace-id", str(uuid.uuid4()), "--user-id", "PASSTOKEN"]
    app = ["--port", "llm", "--plugin", "fake", "--secrets", '{"api_key": "PASSTOKEN"}']
    assert cli.main(["integrations", "set", *ids, *app]) == 1
    assert tags == {"command": "integrations"}


@pytest.mark.parametrize("field", ["settings", "secrets"])
def test_cli_reports_malformed_app_json_without_its_text(
    capsys: pytest.CaptureFixture[str], field: str
) -> None:
    given = {"settings": None, "secrets": None, field: "{'api_key': 'PASSTOKEN'}"}
    ids = {"workspace_id": str(uuid.uuid4()), "user_id": str(uuid.uuid4())}
    args = argparse.Namespace(**ids, port="llm", plugin="fake", **given)
    try:
        code = cli._handle_integrations_set(args)
    except ValueError:
        code = -1  # uncaught
    assert code == 1
    assert "PASSTOKEN" not in capsys.readouterr().err


@pytest.mark.parametrize("http", [httpx, httpx2], ids=["httpx", "httpx2"])
def test_log_of_the_mcp_server_holds_no_request_address(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture, http: Any
) -> None:
    root = logging.getLogger()
    caplog.set_level(logging.WARNING)
    caplog.handler.setLevel(logging.NOTSET)
    monkeypatch.setattr(root, "handlers", [])
    MCPServer(name="probe")  # its package sets the root logger to INFO
    assert root.level == logging.INFO
    root.addHandler(caplog.handler)
    transport = http.MockTransport(lambda _request: http.Response(200, json={}))
    with http.Client(transport=transport) as client:
        client.post("https://ai.example.com" + KEYED_PATH)
    logging.getLogger("engine.probe").info("other lines stay")
    assert "other lines stay" in caplog.text
    assert [s for s in SECRETS if s in caplog.text] == []


@pytest.mark.parametrize("http", [httpx, httpx2], ids=["httpx", "httpx2"])
def test_trail_of_requests_is_dropped_from_reports(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture, http: Any
) -> None:
    """The real SDK options with a real client, also after something sets its log level again."""
    options: dict[str, Any] = {}
    monkeypatch.setattr("sentry_sdk.init", lambda **kwargs: options.update(kwargs))
    assert observability.init_sentry("https://public@sentry.example.com/1") is True
    for name in ("httpx", "httpx2"):
        caplog.set_level(logging.INFO, logger=name)
    reports: list[Any] = []

    def _record(event: Any, hint: Any) -> None:
        reports.append(options["before_send"](event, hint))

    client = sentry_sdk.Client(**{**options, "before_send": _record})
    transport = http.MockTransport(lambda _request: http.Response(200, json={}))
    with sentry_sdk.scope.use_isolation_scope(sentry_sdk.Scope(client=client)):
        sentry_sdk.add_breadcrumb(category="stage", message="research")
        with http.Client(transport=transport) as session:
            session.get("https://ai.example.com" + KEYED_PATH)
        sentry_sdk.capture_message("failed")
    client.close()
    assert KEYED_PATH in caplog.text  # the client did log the request
    [report] = reports
    assert [crumb["category"] for crumb in report["breadcrumbs"]["values"]] == ["stage"]
    assert [s for s in SECRETS if s in json.dumps(report, default=str)] == []


@pytest.mark.parametrize("module", ["engine.api.app", "engine.__main__", "engine.mcp.server"])
def test_each_process_keeps_request_addresses_out_of_its_log(module: str) -> None:
    code = (
        f"import logging, {module}; "
        "print([logging.getLogger(n).level for n in ('httpx', 'httpx2')])"
    )
    ran = subprocess.run(  # noqa: S603
        [sys.executable, "-c", code], capture_output=True, text=True, check=False
    )
    assert ran.stdout.strip() == str([logging.WARNING] * 2), ran.stderr


def test_crawl_log_names_the_origin_of_its_sitemap(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    def _refuse(*_args: Any, **_kwargs: Any) -> list[dict[str, Any]]:
        raise ValueError("refused")

    monkeypatch.setattr("engine.sitemap.fetch_sitemap_articles", _refuse)
    with caplog.at_level(logging.DEBUG):
        found = crawler._discover_sitemap_urls(
            "https://h.example.com",
            canonical_host="h.example.com",
            explicit_sitemap="https://h.example.com" + KEYED_PATH,
            timeout=1.0,
        )
    assert found == []
    assert "https://h.example.com: refused" in caplog.text
    assert [s for s in SECRETS if s in caplog.text] == []


def test_refused_crawl_address_is_not_repeated() -> None:
    with pytest.raises(ValueError, match="Invalid crawl start URL") as refused:
        crawler.crawl_site("ftp://feed-user:PASSTOKEN@h.example.com" + KEYED_PATH)
    assert [s for s in SECRETS if s in str(refused.value)] == []


@pytest.mark.parametrize(
    ("read", "refusal"),
    [
        (sitemap.fetch_sitemap_articles, "URL has a malformed host"),
        (crawler.crawl_site, "Invalid crawl start URL: use http or https and a host name"),
        (crawler.normalize_crawl_url, ""),
        (check_tls_days_left, ""),
    ],
    ids=["sitemap", "crawl", "crawl-link", "monitor"],
)
def test_host_that_python_refuses_is_not_repeated(read: Callable[[str], Any], refusal: str) -> None:
    text = ""
    try:
        assert read(BAD_HOST) is None
    except (ValueError, safe_http.SafeHTTPError) as exc:
        text = str(exc)
    assert text == refusal


@pytest.mark.parametrize(
    "listing",
    [
        "<sitemapindex><sitemap><loc>{}</loc></sitemap></sitemapindex>",
        "<urlset><url><loc>{}</loc></url></urlset>",
    ],
    ids=["child", "article"],
)
@pytest.mark.parametrize("fetch_titles", [False, True])
def test_sitemap_entry_with_a_host_that_python_refuses_is_not_repeated(
    monkeypatch: pytest.MonkeyPatch, listing: str, *, fetch_titles: bool
) -> None:
    monkeypatch.setattr("engine.safe_http.resolve_and_validate_host", lambda host: None)
    content = listing.format(BAD_HOST).encode()
    page = SafeResponse(status_code=200, headers={}, content=content)
    monkeypatch.setattr("engine.safe_http.safe_request", lambda *args, **kwargs: page)
    text = ""
    try:
        sitemap.fetch_sitemap_articles(
            "https://h.example.com/sitemap.xml", fetch_titles=fetch_titles
        )
    except (ValueError, safe_http.SafeHTTPError) as exc:
        text = str(exc)
    assert text == "URL has a malformed host"


def test_page_link_with_a_host_that_python_refuses_is_skipped() -> None:
    page = f'<a href="{BAD_HOST}">a</a><a href="/b">b</a><a href="https://o.example.com/c">c</a>'
    links: Any = None
    with contextlib.suppress(ValueError):
        links = extract_links("https://h.example.com/", page)
    assert links == (["https://h.example.com/b"], ["https://o.example.com/c"])
    parser = _MetadataAndLinkParser("https://h.example.com/")
    with contextlib.suppress(ValueError):
        parser.feed(page)
    assert parser.outbound_links == ["https://o.example.com/c"]
    report = None
    with contextlib.suppress(ValueError):
        report = audit_url(
            "https://h.example.com/", html_text=page, robots_txt="", has_llms_txt=False
        )
    assert report is not None


def test_crawl_goes_on_after_a_redirect_that_python_refuses(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def _answer(_method: str, url: str, **_kwargs: Any) -> SafeResponse:
        if url.endswith("/moved"):
            return SafeResponse(status_code=302, headers={"Location": BAD_HOST}, content=b"")
        return SafeResponse(
            status_code=200,
            headers={},
            content=b'<a href="/moved">a</a><a href="/next">b</a>',
        )

    monkeypatch.setattr("engine.safe_http.safe_request", _answer)
    monkeypatch.setattr(sitemap, "fetch_sitemap_articles", lambda *args, **kwargs: [])
    pages: list[str] = []
    chains = ""
    with contextlib.suppress(ValueError):
        report = crawler.crawl_site("https://h.example.com/")
        pages = [page.url for page in report.pages]
        chains = json.dumps(report.redirect_chains)
    assert "https://h.example.com/next" in pages
    assert [s for s in SECRETS if s in chains] == []


@pytest.mark.parametrize("status", [301, 302, 303, 307, 308])
def test_redirect_to_a_host_that_python_refuses_is_a_refused_address(
    monkeypatch: pytest.MonkeyPatch, status: int
) -> None:
    class Move(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            self.send_response(status)
            self.send_header("Location", "https://feed-user:PASSTOKEN@[h.example.com/a")
            self.end_headers()

        def log_message(self, *args: object) -> None:
            del args

    monkeypatch.setattr("engine.safe_http.resolve_and_validate_host", lambda host: None)
    server = HTTPServer(("127.0.0.1", 0), Move)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        text = _refused(
            safe_http.safe_request,
            "GET",
            f"http://127.0.0.1:{server.server_port}/",
            is_production=False,
        )
    finally:
        server.shutdown()
        server.server_close()
    assert text == "URL has a malformed host"


def test_redirect_check_does_not_repeat_a_host_that_python_refuses() -> None:
    handler = safe_http.SafeRedirectHandler(initial_host="h.example.com")
    req = urllib.request.Request("https://h.example.com/")  # noqa: S310
    text = _refused(handler.redirect_request, req, None, 302, "Found", {}, BAD_HOST)
    assert text == "URL has a malformed host"


def test_failed_document_write_names_the_workspace_only() -> None:
    conn = MagicMock()
    conn.cursor.return_value.__enter__.return_value.fetchone.return_value = None
    ws, page = uuid.uuid4(), "https://h.example.com" + KEYED_PATH
    with pytest.raises(RuntimeError) as refused:
        db.upsert_document(
            conn,
            workspace_id=ws,
            url=page,
            canonical_url=page,
            title="Lenses",
            date_status="unknown",
            fetch_status="ok",
        )
    assert str(refused.value) == f"Failed to upsert document in workspace {ws}"


@pytest.mark.parametrize(
    "url", ["ftp://h.example.com/PATHTOKEN", "https://h.example.com:PASSTOKEN/a"]
)
def test_refused_article_address_is_not_repeated(url: str) -> None:
    with pytest.raises(ValueError, match=r".") as refused:
        research.canonicalize_url(url)
    assert str(refused.value).startswith("Invalid URL")
    assert [s for s in SECRETS if s in str(refused.value)] == []


def test_evidence_logs_name_the_origin_of_a_page(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    page = "https://h.example.com" + KEYED_PATH
    hit = ResearchRecord(headline="Lenses", source="News", url=page, summary="s")
    refuse = MagicMock(side_effect=RuntimeError("refused"))
    monkeypatch.setattr(brief.budget, "check_run_budget", MagicMock())
    monkeypatch.setattr(brief.research, "extract_evidence_facts_for_document", refuse)
    ws = uuid.uuid4()
    config = brief._EvidenceAttachmentConfig(run_id=uuid.uuid4())
    common: dict[str, Any] = {
        "workspace_id": ws,
        "opp_title": "Lenses",
        "locale": "en-US",
        "market": "US",
        "search_port": MagicMock(search=MagicMock(return_value=[hit])),
        "extractor_port": MagicMock(extract=refuse),
        "attach_cfg": config,
        "cap_state": {},
    }
    with caplog.at_level(logging.DEBUG):
        brief._search_source_for_evidence(MagicMock(), source_row={"domain": "h"}, **common)
        deep = resolve_research_profile("deep")
        brief._run_open_web_evidence_sweep(MagicMock(), profile=deep, **common)
        brief._maybe_extract_attached_facts(
            MagicMock(),
            workspace_id=ws,
            doc_row={},
            canonical=page,
            attach_cfg=config,
            cap_state={},
        )
    assert "Evidence extraction failed for 'https://h.example.com': refused" in caplog.text
    assert "Open-web evidence extract failed (https://h.example.com): refused" in caplog.text
    assert "Evidence fact extraction failed for 'https://h.example.com': refused" in caplog.text
    assert [s for s in SECRETS if s in caplog.text] == []


@pytest.mark.parametrize(
    ("url", "shown"),
    [
        (
            "https://feed-user:PASSTOKEN@h.example.com:8443/a/@writer?q=QUERYTOKEN#PATHTOKEN",
            "https://h.example.com:8443/a/@writer",
        ),
        ("https://feed-user:PASS/TOKEN@h.example.com/a", "hidden address"),
    ],
)
def test_monitor_events_hold_no_url_credential(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch, url: str, shown: str
) -> None:
    ws, _user, _campaign = _setup_test_workspace_and_campaign(db_conn)
    monitor_id = db.upsert_url_monitor(db_conn, workspace_id=ws, url=url)
    db.update_url_monitor_result(
        db_conn,
        workspace_id=ws,
        monitor_id=monitor_id,
        last_score=100.0,
        last_checks=[],
        last_tls_days_left=60,
        last_status="ok",
    )
    page = SafeResponse(status_code=200, headers={}, content=b"<html><body>x</body></html>")
    monkeypatch.setattr("engine.safe_http.safe_request", lambda *args, **kwargs: page)
    result = run_route_monitor(db_conn, workspace_id=ws, url=url, tls_checker=lambda _url: 1)
    kinds = ["audit.score_dropped", "audit.critical_issue", "monitor.tls_expiring"]
    assert result["events_emitted"] == kinds
    events = [db.list_events(db_conn, workspace_id=ws, event_type=kind) for kind in kinds]
    assert [event["payload"]["url"] for [event] in events] == [shown] * 3


def _export(tmp_path: Path, base_url: str) -> Any:
    settings = MarkdownExportPublisher.Settings(export_dir=str(tmp_path), base_url=base_url)
    return MarkdownExportPublisher(settings).publish(
        PublishRequest(
            draft_id=uuid.uuid4(),
            draft=_sample_draft(),
            locale="pt-BR",
            destination="markdown_export",
            mode="draft",
        )
    )


@pytest.mark.parametrize(
    ("base_url", "shown"),
    [
        (
            "https://feed-user:PASSTOKEN@h.example.com/blog/?q=QUERYTOKEN",
            "https://h.example.com/blog/optometria-preventiva-varejo",
        ),
        (
            "https://feed-user:PASSTOKEN@h.example.com/#/blog",
            "https://h.example.com/#/blog/optometria-preventiva-varejo",
        ),
    ],
    ids=["path", "hash-route"],
)
def test_exported_article_address_has_no_credential_of_the_app(
    tmp_path: Path, base_url: str, shown: str
) -> None:
    assert _export(tmp_path, base_url).url == shown


@pytest.mark.parametrize(
    "base_url", ["https://feed-user:12345/PASSTOKEN@h.example.com/a", "https://h.example.com:bad/a"]
)
def test_export_with_an_address_that_cannot_be_read_is_refused(
    tmp_path: Path, base_url: str
) -> None:
    text = ""
    try:
        _export(tmp_path, base_url)
    except PublishError as exc:
        text = str(exc)
    assert text == (
        "The base_url of the export app has a malformed host or port, or an '@' that can follow a "
        "password. An admin must save the app again with a corrected address."
    )
    assert list(tmp_path.rglob("*.md")) == []


@pytest.mark.parametrize(
    "url",
    [
        "https://feed-user:12345/PASSTOKEN@h.example.com/x",
        "https://PASSTOKEN/x@h.example.com/a",
        "https://feed-user:12?PASSTOKEN@h.example.com/a",
        "https://feed-user:12#PASSTOKEN@h.example.com/a",
        "https://PASSTOKEN%40h.example.com/x",
        "feed-user:PASSTOKEN@h.example.com/x",
        "https:///PATHTOKEN",
    ],
)
def test_address_that_can_hide_a_credential_is_not_shown(url: str) -> None:
    assert safe_http.without_credentials(url) == "hidden address"


@pytest.mark.parametrize(
    "url", ["https://h.example.com/@writer/a?p=1#/@writer", "/posts/a", "file:///exports/a@b.md"]
)
def test_address_without_a_credential_stays_as_it_is(url: str) -> None:
    assert safe_http.without_credentials(url) == url


@pytest.mark.parametrize(
    ("answered", "shown"),
    [
        (
            "https://feed-user:PASSTOKEN@h.example.com/@writer/?p=12",
            "https://h.example.com/@writer/?p=12",
        ),
        (
            "https://feed-user:PASSTOKEN@h.example.com/#/blog/x",
            "https://h.example.com/#/blog/x",
        ),
        ("https://feed-user:PASS/TOKEN@h.example.com/a", "hidden address"),
        ("file:///exports/article.md", "file:///exports/article.md"),
    ],
    ids=["user-part", "hash-route", "no-address", "local-file"],
)
def test_published_event_holds_no_user_part(
    db_conn: psycopg.Connection[Any],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    answered: str,
    shown: str,
) -> None:
    export = MarkdownExportPublisher.publish

    def _publish(self: MarkdownExportPublisher, request: PublishRequest) -> Any:
        return export(self, request).model_copy(update={"url": answered})

    monkeypatch.setattr(MarkdownExportPublisher, "publish", _publish)
    bed = _seed_pass_draft_bed(db_conn, "address")
    ws = bed["workspace_id"]
    services.save_integration(
        db_conn,
        workspace_id=ws,
        user_id=bed["creator_id"],
        port="publisher",
        plugin="markdown_export",
        settings={"export_dir": str(tmp_path)},
    )
    services.decide_draft(
        db_conn,
        workspace_id=ws,
        draft_id=bed["draft"]["id"],
        decision="approved",
        user_id=bed["creator_id"],
    )
    [event] = db.list_events(db_conn, workspace_id=ws, event_type="article.published")
    assert event["payload"]["url"] == shown
    row = db.get_publication_for_draft(
        db_conn, workspace_id=ws, draft_id=bed["draft"]["id"], destination="markdown_export"
    )
    assert row is not None
    assert row["url"] == (None if shown == "hidden address" else shown)


def test_stored_article_address_goes_when_the_new_one_is_hidden(
    db_conn: psycopg.Connection[Any],
) -> None:
    bed = _seed_pass_draft_bed(db_conn, "old-address")
    common: dict[str, Any] = {
        "workspace_id": bed["workspace_id"],
        "draft_id": bed["draft"]["id"],
        "destination": "http_webhook",
        "mode": "live",
        "title": "Lenses",
    }
    old = "https://feed-user:PASSTOKEN@h.example.com/a"
    db.upsert_draft_publication(db_conn, status="published", url=old, **common)
    failed = db.upsert_draft_publication(db_conn, status="failed", error="refused", **common)
    assert failed["url"] == old
    again = db.upsert_draft_publication(db_conn, status="published", url=None, **common)
    assert again["url"] is None
