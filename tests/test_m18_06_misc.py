"""M18-06 S16 Red->Green tests: publish mode, Check all sources (#145)."""

from __future__ import annotations

import uuid
from decimal import Decimal
from typing import Any
from unittest.mock import patch

import psycopg
import pytest

from engine import db, services
from tests import test_m15_03_draft_studio_api as studio_api
from tests.test_m16_01_admin_api import _client, _login, team  # noqa: F401 - pytest fixture


def test_publish_route_passes_mode_and_destination(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    """The publish dialog's mode and destination reach the publish service; bad values are 422."""
    bed = studio_api._bed(db_conn, "pubmode")
    url = f"/api/v1/drafts/{bed['draft']['id']}/publish"
    ws = {"workspace_id": str(bed["workspace_id"])}
    with _client(monkeypatch) as client:
        hdrs = studio_api._login(client, bed["editor"]["email"])
        with patch("engine.services.publish_draft", return_value={"status": "published"}) as pub:
            live = client.post(url, headers=hdrs, json=ws | {"mode": "live", "destination": "blog"})
            default = client.post(url, headers=hdrs, json=ws)
        assert (live.status_code, default.status_code) == (200, 200)
        assert [c.kwargs.get("mode") for c in pub.call_args_list] == ["live", None]
        assert [c.kwargs.get("destination") for c in pub.call_args_list] == ["blog", None]
        for bad in ({"mode": "scheduled"}, {"mode": "now"}, {"destination": "../etc"}):
            with patch("engine.services.publish_draft") as pub:
                resp = client.post(url, headers=hdrs, json=ws | bad)
            assert resp.status_code == 422, bad
            pub.assert_not_called()


def _add_source(client: Any, hdrs: dict[str, str], ws: str, mode: str) -> str:
    domain = f"{mode.replace('_', '-')}-{uuid.uuid4().hex[:6]}.example.com"
    resp = client.post(
        "/api/v1/admin/sources",
        json={
            "workspace_id": ws,
            "name": f"Check {mode}",
            "domain": domain,
            "url": f"https://{domain}/",
            "fetch_mode": "site_search",
            "tier": 2,
            "role": "news",
            "locales": ["en-US"],
            "topics": ["retail"],
        },
        headers=hdrs,
    )
    assert resp.status_code == 201, resp.text
    return str(resp.json()["source"]["id"])


def test_check_all_sources_reports_every_listed_source(
    team: dict[str, Any],  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Sources › Check all returns one row per listed source; a switched-off one is not fetched."""
    ws = str(team["workspace_id"])
    with _client(monkeypatch) as client:
        hdrs = _login(client, team["admin_email"])
        on = _add_source(client, hdrs, ws, "site_search")
        off = _add_source(client, hdrs, ws, "site_search")
        client.put(
            f"/api/v1/admin/sources/{off}/enabled",
            json={"workspace_id": ws, "enabled": False},
            headers=hdrs,
        )
        listed = {s["id"] for s in client.get(f"/api/v1/sources?workspace_id={ws}").json()["items"]}
        resp = client.post("/api/v1/admin/sources/verify", json={"workspace_id": ws}, headers=hdrs)

    assert resp.status_code == 200, resp.text
    rows = {r["source_id"]: r for r in resp.json()["items"]}
    assert set(rows) == listed
    assert rows[off]["status"] == "disabled"
    assert rows[on]["status"] in ("ok", "no_records")
    assert rows[on]["error"] is None


def test_check_all_without_search_app_reports_error(
    db_conn: psycopg.Connection[Any],
    team: dict[str, Any],  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Live mode with no news search app: site-search rows say so; no env key is used."""
    ws = team["workspace_id"]
    with _client(monkeypatch) as client:
        source_id = _add_source(client, _login(client, team["admin_email"]), str(ws), "site_search")
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setattr("engine.integrations.rss.RSSFeedSource.fetch_feed", lambda *_a, **_k: [])
    with patch("engine.integrations.brave.BraveNewsSearch.search") as brave:
        rows = services.verify_workspace_sources(db_conn, workspace_id=ws, user_id=team["admin"])
    brave.assert_not_called()
    mine = next(r for r in rows if r["source_id"] == source_id)
    assert (mine["status"], mine["error"]) == ("error", "No news search app is connected")


def test_check_all_refused_at_monthly_cap(
    db_conn: psycopg.Connection[Any],
    team: dict[str, Any],  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Check all spends on search: at the monthly cap it is refused before any search call."""
    ws = team["workspace_id"]
    services.save_campaign(
        db_conn,
        workspace_id=ws,
        user_id=team["admin"],
        name="Capped",
        locale="en-US",
        market="US",
        articles_per_week=1,
        schedule_cron="0 9 * * 1",
        monthly_cap_usd=Decimal("1.00"),
        run_cap_usd=Decimal("1.00"),
    )
    db.record_usage(
        db_conn, workspace_id=ws, stage="research", kind="api", vendor="fake", cost_usd=Decimal("1")
    )
    db_conn.commit()
    with _client(monkeypatch) as client:
        hdrs = _login(client, team["admin_email"])
        _add_source(client, hdrs, str(ws), "site_search")
        with patch("engine.integrations.fakes.FakeNewsSearch.search") as search:
            resp = client.post(
                "/api/v1/admin/sources/verify", json={"workspace_id": str(ws)}, headers=hdrs
            )
    assert resp.status_code == 402, resp.text
    assert resp.json()["code"] == "BUDGET_CAP_EXCEEDED"
    search.assert_not_called()


def test_check_all_stops_at_the_time_limit(
    db_conn: psycopg.Connection[Any],
    team: dict[str, Any],  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Past the time limit, the remaining enabled sources are marked timed out, not fetched."""
    ws = team["workspace_id"]
    with _client(monkeypatch) as client:
        source_id = _add_source(client, _login(client, team["admin_email"]), str(ws), "site_search")
    monkeypatch.setattr(services, "CHECK_ALL_SECONDS", 0, raising=False)
    with patch("engine.integrations.fakes.FakeNewsSearch.search") as search:
        rows = services.verify_workspace_sources(db_conn, workspace_id=ws, user_id=team["admin"])
    search.assert_not_called()
    mine = next(r for r in rows if r["source_id"] == source_id)
    assert (mine["status"], mine["error"]) == ("error", "Timed out; check again")


def test_check_all_treats_a_misconfigured_search_app_as_not_connected(
    db_conn: psycopg.Connection[Any],
    team: dict[str, Any],  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A broken news search app gives per-row errors, not a failed request."""
    from engine import pipeline
    from engine.integrations.registry import IntegrationMisconfigured

    ws = team["workspace_id"]
    with _client(monkeypatch) as client:
        source_id = _add_source(client, _login(client, team["admin_email"]), str(ws), "site_search")

    def resolve(_conn: Any, **kw: Any) -> Any:
        if kw["port"] == "news_search":
            raise IntegrationMisconfigured("api_key missing")
        return kw["fallback_factory"]()

    monkeypatch.setattr(pipeline, "_resolve_port_adapter", resolve)
    rows = services.verify_workspace_sources(db_conn, workspace_id=ws, user_id=team["admin"])
    mine = next(r for r in rows if r["source_id"] == source_id)
    assert (mine["status"], mine["error"]) == ("error", "No news search app is connected")
