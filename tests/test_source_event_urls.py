"""A credential in a source URL never reaches an event, a run error or a log line."""

from __future__ import annotations

import json
import logging
import threading
import uuid
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import Any

import psycopg
import pytest
import sentry_sdk

from engine import db, observability, pipeline, services
from engine.integrations.rss import RSSFeedSource
from engine.safe_http import SafeResponse
from tests import test_m16_01_admin_api as admin_api
from tests.test_issues_276_278 import SOURCES, _source_body
from tests.test_m16_01_admin_api import _client, _login
from tests.test_pipeline import (
    _make_pipeline_run,
    _seed_test_feed_source,
    _setup_test_workspace_and_campaign,
)

team = admin_api.team
FEED = "https://optics.example.com/feed.xml"
RSS = b'<rss version="2.0"><channel><title>Optics</title></channel></rss>'
# Not inside a test: a report quotes the source lines around the call.
KEYED_PATH = "/PATHTOKEN.xml?q=QUERYTOKEN"
SECRETS = ("PASSTOKEN", "QUERYTOKEN", "PATHTOKEN", "feed-user")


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


def test_error_report_holds_no_feed_url(monkeypatch: pytest.MonkeyPatch) -> None:
    """The real SDK options, integrations and HTTP client, against a local server that refuses."""

    class Refuse(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            self.send_response(403)
            self.end_headers()

        def log_message(self, *args: object) -> None:
            del args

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
                RSSFeedSource().fetch_feed(f"http://127.0.0.1:{server.server_port}{KEYED_PATH}")
            except ValueError as exc:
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
