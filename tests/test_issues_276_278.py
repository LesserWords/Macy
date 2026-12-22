"""Red tests for #276-#278 and #284: Home contract, source topics, and audit payloads."""

from __future__ import annotations

import re
import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import psycopg
import pytest
from cryptography.fernet import Fernet
from starlette.testclient import TestClient

from engine import db, services
from tests import test_m16_01_admin_api as admin_api
from tests import test_m18_05_integration_inheritance as inherit
from tests import test_m18_06_sitemap as sitemap_tests
from tests.test_m16_01_admin_api import _client, _login
from tests.test_m18_05_integration_inheritance import _link, _workspace

ROOT = Path(__file__).resolve().parent.parent
team = admin_api.team
family = inherit.family
fetch_spy = sitemap_tests.fetch_spy
SOURCES = "/api/v1/admin/sources"
HOOK = "https://hooks.example.com/macy"


def _source_body(ws: str, **extra: Any) -> dict[str, Any]:
    return {
        "workspace_id": ws,
        "name": "Optics news",
        "domain": "optics.example.com",
        "url": "https://optics.example.com/",
        "fetch_mode": "site_search",
        "tier": 1,
        "role": "news",
        "locales": ["en-US"],
        **extra,
    }


def _stored_topics(
    conn: psycopg.Connection[Any], team: dict[str, Any], source_id: str
) -> list[str]:
    row = db.get_source(conn, workspace_id=team["workspace_id"], source_id=uuid.UUID(source_id))
    assert row is not None
    return list(row["topics"])


def _events(
    conn: psycopg.Connection[Any], ws: uuid.UUID, event_type: str, entity_type: str
) -> list[dict[str, Any]]:
    rows = db.list_events(conn, workspace_id=ws, event_type=event_type)
    return [r for r in rows if r["entity_type"] == entity_type]


@pytest.fixture
def source(
    team: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> Iterator[tuple[TestClient, dict[str, str], str]]:
    """A logged-in admin and one switched-on source that has topics."""
    with _client(monkeypatch) as client:
        hdrs = _login(client, team["admin_email"])
        body = _source_body(str(team["workspace_id"]), topics=["lenses", "frames"])
        created = client.post(SOURCES, json=body, headers=hdrs)
        assert created.status_code == 201, created.text
        yield client, hdrs, str(created.json()["source"]["id"])


def _edit(
    source: tuple[TestClient, dict[str, str], str], team: dict[str, Any], **extra: Any
) -> None:
    client, hdrs, source_id = source
    body = _source_body(str(team["workspace_id"]), source_id=source_id, **extra)
    edited = client.post(SOURCES, json=body, headers=hdrs)
    assert edited.status_code == 201, edited.text


def test_home_type_reads_only_fields_home_returns(
    team: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    source = (ROOT / "web" / "src" / "App.tsx").read_text(encoding="utf-8")
    iface = re.search(r"interface HomeResponse \{(.*?)\n\}", source, re.DOTALL)
    assert iface is not None
    block = re.search(r"status:\s*\{(.*?)\}", iface.group(1), re.DOTALL)
    assert block is not None
    keys = re.findall(r"(\w+)\??\s*:", block.group(1))
    assert len(keys) >= 3
    ws = str(team["workspace_id"])
    with _client(monkeypatch) as client:
        _login(client, team["admin_email"])
        resp = client.get(f"/api/v1/home?workspace_id={ws}")
    assert resp.status_code == 200, resp.text
    assert set(keys) - set(resp.json()["status"]) == set()


def test_source_edit_without_topics_keeps_them(
    team: dict[str, Any],
    db_conn: psycopg.Connection[Any],
    source: tuple[TestClient, dict[str, str], str],
) -> None:
    _edit(source, team, name="Optics daily")
    assert _stored_topics(db_conn, team, source[2]) == ["lenses", "frames"]


def test_source_edit_with_empty_topics_clears_them(
    team: dict[str, Any],
    db_conn: psycopg.Connection[Any],
    source: tuple[TestClient, dict[str, str], str],
) -> None:
    _edit(source, team, name="Optics daily", topics=[])
    assert _stored_topics(db_conn, team, source[2]) == []


def _stored_enabled(conn: psycopg.Connection[Any], team: dict[str, Any], source_id: str) -> bool:
    row = db.get_source(conn, workspace_id=team["workspace_id"], source_id=uuid.UUID(source_id))
    assert row is not None
    return bool(row["enabled"])


def test_source_edit_without_enabled_keeps_it_disabled(
    team: dict[str, Any],
    db_conn: psycopg.Connection[Any],
    source: tuple[TestClient, dict[str, str], str],
) -> None:
    client, hdrs, source_id = source
    off = client.put(
        f"{SOURCES}/{source_id}/enabled",
        json={"workspace_id": str(team["workspace_id"]), "enabled": False},
        headers=hdrs,
    )
    assert off.status_code == 200, off.text
    _edit(source, team, name="Optics daily")
    assert _stored_enabled(db_conn, team, source_id) is False


def test_source_create_without_enabled_is_enabled_and_edit_can_set_it(
    team: dict[str, Any],
    db_conn: psycopg.Connection[Any],
    source: tuple[TestClient, dict[str, str], str],
) -> None:
    assert _stored_enabled(db_conn, team, source[2]) is True
    for wanted in (False, True):
        _edit(source, team, enabled=wanted)
        assert _stored_enabled(db_conn, team, source[2]) is wanted


def test_edit_of_a_switched_off_source_does_not_fetch_its_new_feed(
    team: dict[str, Any],
    db_conn: psycopg.Connection[Any],
    source: tuple[TestClient, dict[str, str], str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def _no_fetch(*args: object, **kwargs: object) -> None:
        pytest.fail("a switched-off source was fetched")

    _edit(source, team, enabled=False)
    monkeypatch.setattr("engine.safe_http.safe_request", _no_fetch)
    _edit(source, team, fetch_mode="feed", feed_url="https://optics.example.com/feed.xml")
    row = db.get_source(db_conn, workspace_id=team["workspace_id"], source_id=uuid.UUID(source[2]))
    assert row is not None
    assert (row["feed_url"], row["enabled"]) == ("https://optics.example.com/feed.xml", False)


def _webhook_setup(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APP_ENCRYPTION_KEY", Fernet.generate_key().decode())
    monkeypatch.setattr("engine.safe_http.resolve_and_validate_host", lambda host: None)


def _webhook_lifecycle(
    conn: psycopg.Connection[Any], team: dict[str, Any], create_url: str, update_url: str
) -> dict[str, Any]:
    ws = team["workspace_id"]
    admin = team["admin"]
    created = services.save_subscription(
        conn, workspace_id=ws, user_id=admin, url=create_url, event_types=["topic.decided"]
    )
    services.save_subscription(
        conn,
        workspace_id=ws,
        user_id=admin,
        url=update_url,
        event_types=["topic.decided"],
        enabled=False,
        subscription_id=created["id"],
    )
    services.delete_subscription(
        conn, workspace_id=ws, subscription_id=created["id"], user_id=admin
    )
    return created


def test_webhook_writes_are_audited_with_before_and_after(
    team: dict[str, Any],
    db_conn: psycopg.Connection[Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _webhook_setup(monkeypatch)
    created = _webhook_lifecycle(db_conn, team, HOOK, "https://other.example.com/macy")
    sub_id = str(created["id"])
    rows = _events(db_conn, team["workspace_id"], "settings.changed", "webhook")
    assert len(rows) == 3
    assert {str(r["entity_id"]) for r in rows} == {sub_id}
    assert {str(r["actor_user_id"]) for r in rows} == {str(team["admin"])}
    payloads = [r["payload"] for r in rows]
    made = [p for p in payloads if p["before"] is None]
    removed = [p for p in payloads if p["after"] is None]
    changed = [p for p in payloads if p["before"] is not None and p["after"] is not None]
    assert (len(made), len(removed), len(changed)) == (1, 1, 1)
    snap = {
        "id": sub_id,
        "url": "https://hooks.example.com",
        "event_types": ["topic.decided"],
        "enabled": True,
    }
    assert made[0] == {"before": None, "after": snap, "url_changed": True}
    assert changed[0]["before"] == snap
    assert changed[0]["after"] == {
        "id": sub_id,
        "url": "https://other.example.com",
        "event_types": ["topic.decided"],
        "enabled": False,
    }
    assert changed[0]["url_changed"] is True
    assert removed[0]["after"] is None
    assert removed[0]["before"]["id"] == sub_id


def test_webhook_audit_holds_no_secret(
    team: dict[str, Any],
    db_conn: psycopg.Connection[Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _webhook_setup(monkeypatch)
    created = _webhook_lifecycle(
        db_conn,
        team,
        "https://user:pw-tok@hooks.example.com:8443/services/PATHTOKEN?key=QUERYTOKEN",
        "https://hooks.example.com:8443/other/PATHTOKEN?key=QUERYTOKEN",
    )
    secret = str(created["secret"])
    assert secret.startswith("whsec_")
    rows = _events(db_conn, team["workspace_id"], "settings.changed", "webhook")
    assert len(rows) >= 3
    for row in rows:
        text = str(row["payload"])
        for forbidden in (secret, "PATHTOKEN", "QUERYTOKEN", "pw-tok"):
            assert forbidden not in text
    made = [r["payload"] for r in rows if r["payload"]["before"] is None]
    assert len(made) == 1
    assert made[0]["after"]["url"] == "https://hooks.example.com:8443"


def test_sitemap_import_is_audited(
    team: dict[str, Any],
    db_conn: psycopg.Connection[Any],
    fetch_spy: list[dict[str, Any]],
) -> None:
    services.import_sitemap(
        db_conn,
        workspace_id=team["workspace_id"],
        user_id=team["admin"],
        sitemap_url="https://blog.example.com/sitemap.xml?key=QUERYTOKEN",
    )
    rows = _events(db_conn, team["workspace_id"], "settings.changed", "sitemap_import")
    assert [r["payload"] for r in rows] == [
        {
            "before": None,
            "after": {
                "sitemap_url": "https://blog.example.com",
                "total": 2,
                "inserted": 2,
                "updated": 0,
                "skipped": 0,
            },
        }
    ]


def test_capability_change_records_the_value_before(
    team: dict[str, Any],
    db_conn: psycopg.Connection[Any],
) -> None:
    ws = team["workspace_id"]
    for caps in (["seo-audit"], []):
        services.set_enabled_capabilities(
            db_conn, workspace_id=ws, user_id=team["admin"], enabled_capabilities=caps
        )
    rows = db.list_events(db_conn, workspace_id=ws, event_type="workspace.capabilities_updated")
    payloads = [
        r["payload"] for r in rows if r["payload"]["enabled_capabilities"] == ["core-compliance"]
    ]
    assert payloads == [
        {
            "before": {"enabled_capabilities": ["core-compliance", "seo-audit"]},
            "after": {"enabled_capabilities": ["core-compliance"]},
            "enabled_capabilities": ["core-compliance"],
        }
    ]


def _link_events(conn: psycopg.Connection[Any], ws: uuid.UUID) -> list[dict[str, Any]]:
    return [r["payload"] for r in _events(conn, ws, "settings.changed", "integration_link")]


def test_app_link_set_records_the_previous_parent(
    db_conn: psycopg.Connection[Any],
    family: dict[str, Any],
) -> None:
    first = _link(db_conn, family)
    parent2, _slug = _workspace(db_conn, "i276-parent2")
    db.create_membership(db_conn, workspace_id=parent2, user_id=family["user"], role="owner")
    services.save_integration(
        db_conn,
        workspace_id=parent2,
        user_id=family["user"],
        port="llm",
        plugin="fake",
        settings={"model_name": "second-model"},
        secrets={"api_key": "sk-second-secret-1"},
    )
    services.set_integration_parent(
        db_conn,
        workspace_id=family["child"],
        user_id=family["user"],
        parent_workspace_id=parent2,
        port="llm",
    )
    child = _link_events(db_conn, family["child"])
    by_parent = {p["parent_workspace_id"]: p for p in child}
    assert by_parent[str(family["parent"])]["previous"] == {p: None for p in first["ports"]}
    assert by_parent[str(parent2)]["previous"] == {"llm": str(family["parent"])}
    parent_side = _link_events(db_conn, parent2)
    assert parent_side
    assert all("previous" not in p for p in parent_side)


def test_app_link_clear_records_the_previous_parent(
    db_conn: psycopg.Connection[Any],
    family: dict[str, Any],
) -> None:
    _link(db_conn, family, port="llm")
    services.clear_integration_parent(
        db_conn, workspace_id=family["child"], user_id=family["user"], port="llm"
    )
    cleared = [
        p
        for p in _link_events(db_conn, family["child"])
        if "parent_workspace_id" in p and p["parent_workspace_id"] is None
    ]
    assert len(cleared) == 1
    assert cleared[0]["previous"] == {"llm": str(family["parent"])}


def test_capability_change_repairs_an_unknown_stored_slug(
    team: dict[str, Any],
    db_conn: psycopg.Connection[Any],
) -> None:
    ws = team["workspace_id"]
    db.update_workspace_config(
        db_conn, workspace_id=ws, config={"enabled_capabilities": ["removed-plugin"]}
    )
    services.set_enabled_capabilities(
        db_conn, workspace_id=ws, user_id=team["admin"], enabled_capabilities=["seo-audit"]
    )
    events = db.list_events(db_conn, workspace_id=ws, event_type="workspace.capabilities_updated")
    # The fixture's own capability change is in the log too.
    assert {"enabled_capabilities": ["removed-plugin"]} in [e["payload"]["before"] for e in events]


def test_sitemap_import_from_a_local_file_is_audited_without_its_path(
    team: dict[str, Any],
    db_conn: psycopg.Connection[Any],
    fetch_spy: list[dict[str, Any]],
) -> None:
    ws = team["workspace_id"]
    services.import_sitemap(
        db_conn, workspace_id=ws, user_id=team["admin"], sitemap_url="feeds/private/sitemap.xml"
    )
    events = _events(db_conn, ws, "settings.changed", "sitemap_import")
    assert [e["payload"]["after"]["sitemap_url"] for e in events] == ["local file"]


@pytest.mark.parametrize(
    ("update_url", "changed"),
    [("https://hooks.example.com/other", True), (HOOK, False)],
)
def test_webhook_audit_flags_a_change_that_masking_hides(
    team: dict[str, Any],
    db_conn: psycopg.Connection[Any],
    monkeypatch: pytest.MonkeyPatch,
    update_url: str,
    changed: bool,
) -> None:
    _webhook_setup(monkeypatch)
    ws = team["workspace_id"]
    common: dict[str, Any] = {
        "workspace_id": ws,
        "user_id": team["admin"],
        "event_types": ["topic.decided"],
    }
    created = services.save_subscription(db_conn, url=HOOK, **common)
    services.save_subscription(db_conn, url=update_url, subscription_id=created["id"], **common)
    updates = [
        e["payload"]
        for e in _events(db_conn, ws, "settings.changed", "webhook")
        if e["payload"]["before"] is not None and e["payload"]["after"] is not None
    ]
    assert [(p["after"]["url"], p["url_changed"]) for p in updates] == [
        ("https://hooks.example.com", changed)
    ]
