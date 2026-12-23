"""Red test for #317: a source switch that overlaps an edit keeps the edit and its audit chain."""

from __future__ import annotations

import uuid
from typing import Any

import psycopg
import pytest

from engine import db, services
from tests.concurrency import after_first_read, assert_before_chain, make_workspace


def _source_events(conn: psycopg.Connection[Any], ws: uuid.UUID) -> list[dict[str, Any]]:
    rows = db.list_events(conn, workspace_id=ws, event_type="settings.changed")
    return [r["payload"] for r in rows if r["entity_type"] == "source"]


def test_a_source_switch_during_an_edit_keeps_the_edit(
    db_conn: psycopg.Connection[Any],
    monkeypatch: pytest.MonkeyPatch,
    request: pytest.FixtureRequest,
) -> None:
    ws, admin = make_workspace(db_conn, "i317-switch")
    domain = f"src-{uuid.uuid4().hex[:8]}.example.com"
    fields: dict[str, Any] = {
        "workspace_id": ws,
        "user_id": admin,
        "domain": domain,
        "url": f"https://{domain}/",
        "fetch_mode": "site_search",
        "tier": 1,
        "role": "news",
        "locales": ["en-US"],
    }
    created = services.save_source(db_conn, name="Feed news", **fields)
    source_id = created["id"]

    second = after_first_read(
        monkeypatch,
        request,
        "get_source",
        db_conn,
        lambda other: services.save_source(
            other, name="Feed news daily", source_id=source_id, **fields
        ),
    )
    services.set_source_enabled(
        db_conn, workspace_id=ws, user_id=admin, source_id=source_id, enabled=False
    )
    assert second.finish() is None

    stored = db.get_source(db_conn, workspace_id=ws, source_id=source_id)
    assert stored is not None
    assert stored["name"] == "Feed news daily"
    assert stored["enabled"] is False
    payloads = _source_events(db_conn, ws)
    (creation,) = [p for p in payloads if p["before"] is None]
    updates = [p for p in payloads if p["before"] is not None]
    assert_before_chain(updates, creation["after"])
