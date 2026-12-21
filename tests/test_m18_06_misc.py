"""M18-06 S16 Red->Green tests: publish mode, Check all sources (#145)."""

from __future__ import annotations

import uuid
from decimal import Decimal
from typing import Any
from unittest.mock import patch

import psycopg
import pytest

from engine import db, passwords, services
from tests import test_m15_03_draft_studio_api as studio_api
from tests.test_m16_01_admin_api import _client, _login, team  # noqa: F401 - pytest fixture


def test_publish_route_passes_mode_only(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    """The dialog's mode reaches the publish service; bad modes and a destination are 422."""
    bed = studio_api._bed(db_conn, "pubmode")
    url = f"/api/v1/drafts/{bed['draft']['id']}/publish"
    ws = {"workspace_id": str(bed["workspace_id"])}
    with _client(monkeypatch) as client:
        hdrs = studio_api._login(client, bed["editor"]["email"])
        with patch("engine.services.publish_draft", return_value={"status": "published"}) as pub:
            live = client.post(url, headers=hdrs, json=ws | {"mode": "live"})
            default = client.post(url, headers=hdrs, json=ws)
        assert (live.status_code, default.status_code) == (200, 200)
        assert [c.kwargs.get("mode") for c in pub.call_args_list] == ["live", None]
        assert [c.kwargs.get("destination") for c in pub.call_args_list] == [None, None]
        for bad in ({"mode": "scheduled"}, {"mode": "now"}, {"destination": "blog"}):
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
    """A broken search or feed app gives per-row results, not a failed request."""
    from engine import pipeline
    from engine.integrations.registry import IntegrationMisconfigured

    ws = team["workspace_id"]
    with _client(monkeypatch) as client:
        source_id = _add_source(client, _login(client, team["admin_email"]), str(ws), "site_search")

    def resolve(_conn: Any, **kw: Any) -> Any:
        raise IntegrationMisconfigured("api_key missing")

    monkeypatch.setattr(pipeline, "_resolve_port_adapter", resolve)
    rows = services.verify_workspace_sources(db_conn, workspace_id=ws, user_id=team["admin"])
    mine = next(r for r in rows if r["source_id"] == source_id)
    assert (mine["status"], mine["error"]) == ("error", "No news search app is connected")


def _publish_bed(
    db_conn: psycopg.Connection[Any],
    tmp_path: Any,
    tag: str,
    monkeypatch: pytest.MonkeyPatch,
    *,
    approve: bool = True,
) -> dict[str, Any]:
    """Approved-draft bed with a real markdown_export publisher and a signed-in-able creator."""
    from engine import safe_http
    from tests.test_publishing import _seed_pass_draft_bed

    monkeypatch.setattr(safe_http, "resolve_and_validate_host", lambda _host: ["93.184.216.34"])

    bed = _seed_pass_draft_bed(db_conn, tag)
    services.save_integration(
        db_conn,
        workspace_id=bed["workspace_id"],
        user_id=bed["creator_id"],
        port="publisher",
        plugin="markdown_export",
        settings={"export_dir": str(tmp_path), "base_url": "https://blog.example.com"},
    )
    if approve:
        services.decide_draft(
            db_conn,
            workspace_id=bed["workspace_id"],
            draft_id=bed["draft"]["id"],
            decision="approved",
            user_id=bed["creator_id"],
        )
    row = db_conn.execute("SELECT email FROM users WHERE id = %s", (bed["creator_id"],)).fetchone()
    bed["email"] = row[0]  # type: ignore[index]
    db.set_user_password_hash(
        db_conn,
        user_id=bed["creator_id"],
        password_hash=passwords.hash_password(studio_api.PASSWORD),
    )
    db_conn.commit()
    return bed


def _publish(client: Any, hdrs: dict[str, str], bed: dict[str, Any], mode: str | None) -> Any:
    body: dict[str, Any] = {"workspace_id": str(bed["workspace_id"])}
    if mode:
        body["mode"] = mode
    return client.post(f"/api/v1/drafts/{bed['draft']['id']}/publish", json=body, headers=hdrs)


def test_publish_draft_then_live_records_who_took_it_public(
    db_conn: psycopg.Connection[Any], tmp_path: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Switching a published draft to live leaves an event with the actor; mode stays real."""
    bed = _publish_bed(db_conn, tmp_path, "modeevt", monkeypatch)
    with _client(monkeypatch) as client:
        hdrs = studio_api._login(client, bed["email"])
        first = _publish(client, hdrs, bed, "draft")
        live = _publish(client, hdrs, bed, "live")
    assert (first.status_code, live.status_code) == (200, 200)
    assert live.json()["mode"] == "live"
    ws = bed["workspace_id"]
    changed = db.list_events(db_conn, workspace_id=ws, event_type="publication.mode_changed")
    assert [(e["payload"]["from_mode"], e["payload"]["to_mode"]) for e in changed] == [
        ("draft", "live")
    ]
    assert changed[0]["actor_user_id"] == bed["creator_id"]
    # Same mode again is not a change.
    with _client(monkeypatch) as client:
        _publish(client, studio_api._login(client, bed["email"]), bed, "live")
    assert len(db.list_events(db_conn, workspace_id=ws, event_type="publication.mode_changed")) == 1


def test_publish_route_refuses_unapproved_and_staging_forces_draft(
    db_conn: psycopg.Connection[Any], tmp_path: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """mode=live cannot skip approval, and staging still wins over the editor's choice."""
    pending = _publish_bed(db_conn, tmp_path, "unappr", monkeypatch, approve=False)
    with _client(monkeypatch) as client:
        refused = _publish(client, studio_api._login(client, pending["email"]), pending, "live")
    assert refused.status_code >= 400
    assert (
        db.list_publications_for_draft(
            db_conn, workspace_id=pending["workspace_id"], draft_id=pending["draft"]["id"]
        )
        == []
    )

    staged = _publish_bed(db_conn, tmp_path, "staging", monkeypatch)
    with _client(monkeypatch) as client:
        hdrs = studio_api._login(client, staged["email"])  # staging cookies need https
        monkeypatch.setenv("APP_ENV", "staging")
        resp = _publish(client, hdrs, staged, "live")
    assert resp.status_code == 200, resp.text
    assert resp.json()["mode"] == "draft"


def test_publish_route_refuses_a_viewer(
    db_conn: psycopg.Connection[Any], tmp_path: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A viewer cannot publish live."""
    bed = studio_api._bed(db_conn, "pubviewer", draft_status="approved")
    with _client(monkeypatch) as client:
        resp = _publish(client, studio_api._login(client, bed["viewer"]["email"]), bed, "live")
    assert resp.status_code == 403


class _PaidSearch:
    """Search stand-in that costs US$ 0.005 a call, recorded like the real adapter does."""

    def __init__(self, conn: Any, workspace_id: uuid.UUID) -> None:
        self.settings = type("S", (), {"unit_cost_usd": Decimal("0.005")})()
        self.calls = 0
        self._conn, self._ws = conn, workspace_id

    def search(self, *_a: Any, **_k: Any) -> list[Any]:
        self.calls += 1
        db.record_usage(
            self._conn,
            workspace_id=self._ws,
            stage="research",
            kind="api",
            vendor="brave",
            cost_usd=Decimal("0.005"),
        )
        return []


def _paid_search(monkeypatch: pytest.MonkeyPatch, conn: Any, ws: uuid.UUID) -> _PaidSearch:
    from engine import pipeline

    search = _PaidSearch(conn, ws)
    real = pipeline._resolve_port_adapter

    def resolve(c: Any, **kw: Any) -> Any:
        return search if kw["port"] == "news_search" else real(c, **kw)

    monkeypatch.setattr(pipeline, "_resolve_port_adapter", resolve)
    return search


def _three_search_sources(client: Any, hdrs: dict[str, str], ws: str) -> list[str]:
    return [_add_source(client, hdrs, ws, "site_search") for _ in range(3)]


def _hide_global_sources(conn: psycopg.Connection[Any], ws: uuid.UUID) -> None:
    """A reused DB keeps the global sources e2e journeys seed (#225); they would use the cap.

    The test's own workspace moves to a pack that no global source has, so Check all
    lists only the workspace's sources. The shared sources stay as they are.
    """
    conn.execute("UPDATE workspaces SET industry_pack = 'no-shared-225' WHERE id = %s", (ws,))


def test_check_all_checks_the_cap_before_each_paid_search(
    db_conn: psycopg.Connection[Any],
    team: dict[str, Any],  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """With room for two calls, the third source reports the cap and spend stays under it."""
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
        monthly_cap_usd=Decimal("0.01"),
        run_cap_usd=Decimal("0.01"),
    )
    db_conn.commit()
    with _client(monkeypatch) as client:
        _three_search_sources(client, _login(client, team["admin_email"]), str(ws))
    _hide_global_sources(db_conn, ws)
    search = _paid_search(monkeypatch, db_conn, ws)
    rows = services.verify_workspace_sources(db_conn, workspace_id=ws, user_id=team["admin"])
    assert search.calls == 2
    errors = sorted(r["error"] or "" for r in rows if r["status"] == "error")
    assert errors == ["Monthly budget cap reached"]
    ledger = db_conn.execute(
        "SELECT count(*) FROM usage_ledger WHERE workspace_id = %s AND vendor = 'brave'", (ws,)
    ).fetchone()
    assert ledger == (2,)


def test_check_all_refuses_paid_search_without_a_monthly_cap(
    db_conn: psycopg.Connection[Any],
    team: dict[str, Any],  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """No campaign means no cap to check against, so paid search is not run at all."""
    ws = team["workspace_id"]
    with _client(monkeypatch) as client:
        _three_search_sources(client, _login(client, team["admin_email"]), str(ws))
    _hide_global_sources(db_conn, ws)
    search = _paid_search(monkeypatch, db_conn, ws)
    rows = services.verify_workspace_sources(db_conn, workspace_id=ws, user_id=team["admin"])
    assert search.calls == 0
    assert {r["error"] for r in rows if r["status"] == "error"} == {
        "Set a monthly budget cap before checking search sources"
    }
