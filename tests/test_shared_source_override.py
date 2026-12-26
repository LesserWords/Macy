"""A workspace switches a shared source for itself only and cannot change the shared row."""

from __future__ import annotations

import uuid
from collections.abc import Iterator
from datetime import datetime
from typing import Any

import psycopg
import pytest
from psycopg.rows import dict_row

from engine import db, pipeline, services, strategy
from engine.contracts import ResearchRecord
from engine.integrations.fakes import FakeFeedSource
from tests import test_m16_01_admin_api as admin_api
from tests.concurrency import SecondWriter, after_first_read, assert_before_chain
from tests.test_brief import _setup_approved_opportunity_env
from tests.test_issues_276_278 import SOURCES, _source_body
from tests.test_m16_01_admin_api import _client, _login
from tests.test_pipeline import (
    _make_pipeline_run,
    _seed_test_feed_source,
    _setup_test_workspace_and_campaign,
)

team = admin_api.team


def _seed_shared(conn: psycopg.Connection[Any], domain: str) -> dict[str, Any]:
    return db.upsert_pack_source(
        conn,
        industry_pack="general",
        name="Shared optics",
        domain=domain,
        url=f"https://{domain}/",
        feed_url=f"https://{domain}/feed.xml",
        fetch_mode="feed",
        tier=1,
        role="news",
        locales=["pt-BR"],
        topics=["lenses"],
    )


@pytest.fixture
def shared(db_conn: psycopg.Connection[Any]) -> Iterator[dict[str, Any]]:
    """One shared source; the row goes away again, because every workspace reads it (#226)."""
    row = _seed_shared(db_conn, f"shared-{uuid.uuid4().hex[:8]}.example.com")
    yield row
    db_conn.execute("UPDATE documents SET source_id = NULL WHERE source_id = %s", (row["id"],))
    db_conn.execute("DELETE FROM sources WHERE id = %s", (row["id"],))


@pytest.fixture
def other(db_conn: psycopg.Connection[Any]) -> dict[str, Any]:
    """Workspace B, with its own owner and a campaign."""
    ws, user_id, campaign_id = _setup_test_workspace_and_campaign(db_conn)
    return {"workspace_id": ws, "admin": user_id, "campaign_id": campaign_id}


def _row(conn: psycopg.Connection[Any], source_id: Any) -> dict[str, Any]:
    with conn.cursor(row_factory=dict_row) as cur:
        row = cur.execute("SELECT * FROM sources WHERE id = %s", (source_id,)).fetchone()
    assert row is not None
    return row


def _listed(conn: psycopg.Connection[Any], who: dict[str, Any], source_id: Any) -> bool:
    """`enabled` as the Settings list of this workspace shows it."""
    items = services.list_sources(conn, workspace_id=who["workspace_id"], user_id=who["admin"])
    [enabled] = [s["enabled"] for s in items if s["id"] == source_id]
    return bool(enabled)


def _switch(
    conn: psycopg.Connection[Any], who: dict[str, Any], source_id: Any, enabled: bool
) -> dict[str, Any]:
    return services.set_source_enabled(
        conn,
        workspace_id=who["workspace_id"],
        user_id=who["admin"],
        source_id=source_id,
        enabled=enabled,
    )


def _source_events(conn: psycopg.Connection[Any], ws: uuid.UUID, source_id: Any) -> list[Any]:
    rows = db.list_events(conn, workspace_id=ws, event_type="settings.changed")
    return [r for r in rows if r["entity_id"] == source_id]


@pytest.mark.parametrize(
    "edit",
    [
        {"name": "Other name"},
        {"url": "https://other.example.com/", "domain": "other.example.com"},
        {"fetch_mode": "feed", "feed_url": "https://other.example.com/feed.xml"},
        {"role": "data", "tier": 3, "topics": ["other"], "locales": ["en-US"]},
        {"enabled": False},
    ],
    ids=["rename", "re-point", "feed", "retag", "switch-by-edit"],
)
def test_admin_cannot_edit_a_shared_source(
    team: dict[str, Any],
    shared: dict[str, Any],
    db_conn: psycopg.Connection[Any],
    monkeypatch: pytest.MonkeyPatch,
    edit: dict[str, Any],
) -> None:
    fetched: list[str] = []

    def _fetch(method: str, url: str, **kwargs: Any) -> None:
        fetched.append(url)
        raise OSError("no network in tests")

    monkeypatch.setattr("engine.safe_http.safe_request", _fetch)
    before = _row(db_conn, shared["id"])
    same = {"domain": shared["domain"], "url": shared["url"], "name": shared["name"]}
    body = _source_body(
        str(team["workspace_id"]), **{**same, "source_id": str(shared["id"]), **edit}
    )
    with _client(monkeypatch) as client:
        resp = client.post(SOURCES, json=body, headers=_login(client, team["admin_email"]))
    assert (resp.status_code, resp.json().get("code")) == (403, "PERMISSION_DENIED")
    assert "shared" in resp.json()["user_message"]
    assert _row(db_conn, shared["id"]) == before
    assert fetched == []
    assert _source_events(db_conn, team["workspace_id"], shared["id"]) == []


def test_update_never_matches_a_shared_row(
    team: dict[str, Any], shared: dict[str, Any], db_conn: psycopg.Connection[Any]
) -> None:
    fields = ("name", "domain", "url", "feed_url", "fetch_mode", "tier", "role", "locales")
    updated = db.update_source(
        db_conn,
        workspace_id=team["workspace_id"],
        source_id=shared["id"],
        topics=[],
        enabled=False,
        **{k: shared[k] for k in fields},
    )
    assert updated is None
    assert _row(db_conn, shared["id"])["topics"] == ["lenses"]


def test_no_route_deletes_a_shared_source(
    team: dict[str, Any],
    shared: dict[str, Any],
    db_conn: psycopg.Connection[Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    with _client(monkeypatch) as client:
        hdrs = _login(client, team["admin_email"])
        for path in ("", "/enabled"):
            url = f"{SOURCES}/{shared['id']}{path}?workspace_id={team['workspace_id']}"
            assert client.delete(url, headers=hdrs).status_code in (404, 405)
    assert _row(db_conn, shared["id"])["name"] == "Shared optics"


def test_switch_off_applies_to_one_workspace(
    team: dict[str, Any],
    other: dict[str, Any],
    shared: dict[str, Any],
    db_conn: psycopg.Connection[Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    before = _row(db_conn, shared["id"])
    with _client(monkeypatch) as client:
        hdrs = _login(client, team["admin_email"])
        for wanted in (False, True, False):
            resp = client.put(
                f"{SOURCES}/{shared['id']}/enabled",
                json={"workspace_id": str(team["workspace_id"]), "enabled": wanted},
                headers=hdrs,
            )
            assert resp.status_code == 200, resp.text
            assert resp.json()["source"]["enabled"] is wanted
            assert _listed(db_conn, team, shared["id"]) is wanted
            assert _listed(db_conn, other, shared["id"]) is True
    assert _row(db_conn, shared["id"]) == before


def test_two_workspaces_switch_a_shared_source_at_the_same_time(
    team: dict[str, Any],
    other: dict[str, Any],
    shared: dict[str, Any],
    db_conn: psycopg.Connection[Any],
) -> None:
    second = SecondWriter(lambda c: _switch(c, other, shared["id"], False), lock_timeout="2s")
    with db_conn.transaction():
        _switch(db_conn, team, shared["id"], False)
        second.start_and_wait()
    assert second.finish() is None
    assert _listed(db_conn, other, shared["id"]) is False


@pytest.mark.parametrize("stored", [False, True], ids=["first-choice", "stored-choice"])
def test_two_admins_of_a_workspace_switch_a_shared_source_at_the_same_time(  # noqa: PLR0913
    team: dict[str, Any],
    shared: dict[str, Any],
    db_conn: psycopg.Connection[Any],
    monkeypatch: pytest.MonkeyPatch,
    request: pytest.FixtureRequest,
    stored: bool,
) -> None:
    original = True
    if stored:
        original = False
        _switch(db_conn, team, shared["id"], original)
    earlier = {e["id"] for e in _source_events(db_conn, team["workspace_id"], shared["id"])}
    second = after_first_read(
        monkeypatch,
        request,
        "get_source",
        db_conn,
        lambda c: _switch(c, team, shared["id"], original),
    )
    _switch(db_conn, team, shared["id"], not original)
    assert second.finish() is None
    updates = [
        {key: e["payload"][key]["enabled"] for key in ("before", "after")}
        for e in _source_events(db_conn, team["workspace_id"], shared["id"])
        if e["id"] not in earlier
    ]
    assert_before_chain(updates, original)
    assert _listed(db_conn, team, shared["id"]) is original


def test_a_shared_source_of_another_pack_cannot_be_switched(
    team: dict[str, Any],
    shared: dict[str, Any],
    db_conn: psycopg.Connection[Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    db_conn.execute(
        "UPDATE sources SET industry_pack = 'other-pack' WHERE id = %s", (shared["id"],)
    )
    with _client(monkeypatch) as client:
        resp = client.put(
            f"{SOURCES}/{shared['id']}/enabled",
            json={"workspace_id": str(team["workspace_id"]), "enabled": False},
            headers=_login(client, team["admin_email"]),
        )
    assert (resp.status_code, resp.json().get("code")) == (400, "INVALID_REQUEST")
    assert "not found" in resp.json()["user_message"]
    row = db_conn.execute(
        "SELECT 1 FROM workspace_source_overrides WHERE source_id = %s", (shared["id"],)
    ).fetchone()
    assert row is None
    assert _source_events(db_conn, team["workspace_id"], shared["id"]) == []


def test_run_and_check_follow_the_workspace_choice(
    other: dict[str, Any], shared: dict[str, Any], db_conn: psycopg.Connection[Any]
) -> None:
    ws, user_id, campaign_id = _setup_test_workspace_and_campaign(db_conn)
    off = {"workspace_id": ws, "admin": user_id, "campaign_id": campaign_id}
    _switch(db_conn, off, shared["id"], False)

    class RecordingFeed(FakeFeedSource):
        def __init__(self) -> None:
            super().__init__()
            self.urls: list[str] = []

        def fetch_feed(self, url: str, since: datetime | None = None) -> list[ResearchRecord]:
            self.urls.append(url)
            return []

    read: list[bool] = []
    checked: list[str] = []
    for who in (off, other):
        _seed_test_feed_source(db_conn, workspace_id=who["workspace_id"])
        run_id = _make_pipeline_run(
            db_conn,
            workspace_id=who["workspace_id"],
            campaign_id=who["campaign_id"],
            user_id=who["admin"],
        )
        feed = RecordingFeed()
        pipeline.execute_run(db_conn, run_id, workspace_id=who["workspace_id"], feed_adapter=feed)
        assert "https://opticalnews.example.com/rss.xml" in feed.urls
        read.append(shared["feed_url"] in feed.urls)
        rows = services.verify_workspace_sources(
            db_conn, workspace_id=who["workspace_id"], user_id=who["admin"]
        )
        checked += [r["status"] for r in rows if r["source_id"] == str(shared["id"])]
    assert read == [False, True]
    assert checked == ["disabled", "ok"]


def test_brief_evidence_search_uses_the_choice_of_each_workspace(
    db_conn: psycopg.Connection[Any], shared: dict[str, Any]
) -> None:
    # A pack of its own: a brief searches only the first few sources of the pack.
    pack = f"shared-{uuid.uuid4().hex[:6]}"
    db_conn.execute(
        "UPDATE sources SET role = 'data', industry_pack = %s WHERE id = %s", (pack, shared["id"])
    )
    envs = []
    for enabled in (False, True):
        env = _setup_approved_opportunity_env(db_conn, f"shared-{int(enabled)}")
        ws = env["workspace_id"]
        db_conn.execute("UPDATE workspaces SET industry_pack = %s WHERE id = %s", (pack, ws))
        _switch(db_conn, {"workspace_id": ws, "admin": env["user_id"]}, shared["id"], enabled)
        envs.append(env)
    searched: list[bool] = []
    for env in envs:
        ws = env["workspace_id"]
        strategy.brief(
            {"id": env["opportunity"]["id"], "workspace_id": ws},
            conn=db_conn,
            offline=True,
            actor_user_id=env["user_id"],
        )
        found = db_conn.execute(
            "SELECT 1 FROM documents WHERE workspace_id = %s AND source_id = %s",
            (ws, shared["id"]),
        ).fetchone()
        searched.append(found is not None)
    assert searched == [False, True]


def test_a_source_off_for_everyone_can_be_on_for_one_workspace(
    team: dict[str, Any],
    other: dict[str, Any],
    shared: dict[str, Any],
    db_conn: psycopg.Connection[Any],
) -> None:
    db_conn.execute("UPDATE sources SET enabled = false WHERE id = %s", (shared["id"],))
    assert _listed(db_conn, team, shared["id"]) is False
    _switch(db_conn, team, shared["id"], True)
    assert _listed(db_conn, team, shared["id"]) is True
    assert _listed(db_conn, other, shared["id"]) is False
    assert _row(db_conn, shared["id"])["enabled"] is False


def test_a_new_seed_keeps_the_workspace_choice(
    team: dict[str, Any],
    other: dict[str, Any],
    shared: dict[str, Any],
    db_conn: psycopg.Connection[Any],
) -> None:
    _switch(db_conn, team, shared["id"], False)
    assert _seed_shared(db_conn, shared["domain"])["id"] == shared["id"]
    assert _listed(db_conn, team, shared["id"]) is False
    assert _listed(db_conn, other, shared["id"]) is True


def test_switch_is_audited_in_the_acting_workspace(
    team: dict[str, Any],
    other: dict[str, Any],
    shared: dict[str, Any],
    db_conn: psycopg.Connection[Any],
) -> None:
    _switch(db_conn, team, shared["id"], False)
    [event] = _source_events(db_conn, team["workspace_id"], shared["id"])
    assert (event["entity_type"], event["actor_user_id"]) == ("source", team["admin"])
    before, after = event["payload"]["before"], event["payload"]["after"]
    assert (before["enabled"], after["enabled"]) == (True, False)
    assert (before.get("scope"), after.get("scope")) == ("workspace", "workspace")
    assert (before["workspace_id"], after["workspace_id"]) == (None, None)
    assert _source_events(db_conn, other["workspace_id"], shared["id"]) == []
    assert _row(db_conn, shared["id"])["enabled"] is True


@pytest.mark.parametrize("role", ["editor", "viewer"])
def test_editor_and_viewer_cannot_switch_or_edit(
    team: dict[str, Any],
    shared: dict[str, Any],
    db_conn: psycopg.Connection[Any],
    monkeypatch: pytest.MonkeyPatch,
    role: str,
) -> None:
    ws = str(team["workspace_id"])
    with _client(monkeypatch) as client:
        hdrs = _login(client, team[f"{role}_email"])
        off = client.put(
            f"{SOURCES}/{shared['id']}/enabled",
            json={"workspace_id": ws, "enabled": False},
            headers=hdrs,
        )
        edit = client.post(
            SOURCES, json=_source_body(ws, source_id=str(shared["id"])), headers=hdrs
        )
    assert (off.status_code, edit.status_code) == (403, 403)
    assert _listed(db_conn, team, shared["id"]) is True


def test_home_counts_the_choice_of_the_workspace(
    team: dict[str, Any],
    other: dict[str, Any],
    shared: dict[str, Any],
    db_conn: psycopg.Connection[Any],
) -> None:
    def _active(who: dict[str, Any]) -> int:
        status = services.get_workspace_status(
            db_conn, workspace_id=who["workspace_id"], user_id=who["admin"]
        )
        return int(status["active_sources_count"])

    before = (_active(team), _active(other))
    _switch(db_conn, team, shared["id"], False)
    assert (_active(team), _active(other)) == (before[0] - 1, before[1])


def test_admin_of_one_workspace_who_views_another_switches_only_the_first(
    team: dict[str, Any],
    other: dict[str, Any],
    shared: dict[str, Any],
    db_conn: psycopg.Connection[Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    db.create_membership(
        db_conn, workspace_id=other["workspace_id"], user_id=team["admin"], role="viewer"
    )
    with _client(monkeypatch) as client:
        hdrs = _login(client, team["admin_email"])
        codes = [
            client.put(
                f"{SOURCES}/{shared['id']}/enabled",
                json={"workspace_id": str(who["workspace_id"]), "enabled": False},
                headers=hdrs,
            ).status_code
            for who in (other, team)
        ]
    assert codes == [403, 200]
    assert _listed(db_conn, other, shared["id"]) is True
    assert _listed(db_conn, team, shared["id"]) is False


def test_app_role_cannot_delete_a_choice(db_conn: psycopg.Connection[Any]) -> None:
    row = db_conn.execute(
        "SELECT has_table_privilege('app', 'workspace_source_overrides', 'DELETE')"
    ).fetchone()
    assert row == (False,)


def test_own_source_works_as_before(
    team: dict[str, Any], other: dict[str, Any], db_conn: psycopg.Connection[Any]
) -> None:
    own = _seed_test_feed_source(db_conn, workspace_id=team["workspace_id"])
    assert _switch(db_conn, team, own["id"], False)["enabled"] is False
    [event] = _source_events(db_conn, team["workspace_id"], own["id"])
    assert "scope" not in event["payload"]["after"]
    assert _row(db_conn, own["id"])["enabled"] is False
    saved = services.save_source(
        db_conn,
        workspace_id=team["workspace_id"],
        user_id=team["admin"],
        source_id=own["id"],
        name="Renamed",
        domain=own["domain"],
        url=own["url"],
        fetch_mode="site_search",
        tier=2,
        role="news",
        locales=["pt-BR"],
    )
    assert (saved["name"], saved["enabled"]) == ("Renamed", False)
    with pytest.raises(ValueError, match="not found"):
        _switch(db_conn, other, own["id"], True)
    assert _row(db_conn, own["id"])["enabled"] is False
