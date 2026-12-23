"""Red tests for #287: an audit `before` and a kept field come from the row the write locked."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

import psycopg
import pytest
from cryptography.fernet import Fernet

from engine import db, services
from tests.concurrency import (
    SecondWriter,
    after_first_read,
    assert_before_chain,
    make_workspace,
)
from tests.conftest import TEST_DATABASE_URL

HOOK = "https://hooks.example.com/macy"
ORIGINAL_CAPS = {"enabled_capabilities": ["core-compliance"]}


def _events(
    conn: psycopg.Connection[Any], ws: uuid.UUID, event_type: str, entity_type: str
) -> list[dict[str, Any]]:
    rows = db.list_events(conn, workspace_id=ws, event_type=event_type)
    return [r["payload"] for r in rows if r["entity_type"] == entity_type]


def _source_fields(ws: uuid.UUID, admin: uuid.UUID, mode: str) -> dict[str, Any]:
    domain = f"src-{uuid.uuid4().hex[:8]}.example.com"
    fields: dict[str, Any] = {
        "workspace_id": ws,
        "user_id": admin,
        "domain": domain,
        "url": f"https://{domain}/",
        "fetch_mode": mode,
        "tier": 1,
        "role": "news",
        "locales": ["en-US"],
    }
    if mode == "feed":
        fields["feed_url"] = f"https://{domain}/feed.xml"
    return fields


def test_source_switched_off_during_an_edit_stays_off(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    ws, admin = make_workspace(db_conn, "i287-source")
    fields = _source_fields(ws, admin, "feed")
    source_ids: list[uuid.UUID] = []
    calls: list[str] = []

    def fake_fetch(feed_url: str | None, *, should_fetch: bool) -> tuple[str, bool, datetime]:
        calls.append("fetch")
        if len(calls) == 2:
            with db.get_connection(TEST_DATABASE_URL) as other:
                services.save_source(
                    other,
                    name="Feed news",
                    source_id=source_ids[0],
                    enabled=False,
                    topics=["frames"],
                    **fields,
                )
        return str(feed_url), True, datetime.now(UTC)

    monkeypatch.setattr(services, "_validate_and_fetch_feed", fake_fetch)
    created = services.save_source(db_conn, name="Feed news", topics=["lenses"], **fields)
    source_ids.append(created["id"])
    services.save_source(db_conn, name="Feed news daily", source_id=created["id"], **fields)

    stored = db.get_source(db_conn, workspace_id=ws, source_id=created["id"])
    assert stored is not None
    assert stored["enabled"] is False
    assert stored["topics"] == ["frames"]
    edit = [p for p in _events(db_conn, ws, "settings.changed", "source") if _is_edit(p)]
    assert len(edit) == 1
    assert edit[0]["before"]["enabled"] is False
    assert edit[0]["before"]["topics"] == ["frames"]


def test_source_deleted_during_an_edit_is_refused(
    db_conn: psycopg.Connection[Any],
    monkeypatch: pytest.MonkeyPatch,
    request: pytest.FixtureRequest,
) -> None:
    ws, admin = make_workspace(db_conn, "i287-source-gone")
    fields = _source_fields(ws, admin, "site_search")
    created = services.save_source(db_conn, name="Feed news", **fields)

    def delete(other: psycopg.Connection[Any]) -> None:
        other.execute(
            "DELETE FROM sources WHERE workspace_id = %s AND id = %s", (ws, created["id"])
        )

    second = after_first_read(monkeypatch, request, "get_source", db_conn, delete)
    with pytest.raises(ValueError, match="not found"):
        services.save_source(db_conn, name="Feed news daily", source_id=created["id"], **fields)
    assert second.finish() is None
    edit = [p for p in _events(db_conn, ws, "settings.changed", "source") if _is_edit(p)]
    assert edit == []


def test_a_document_is_stored_while_a_source_edit_holds_its_row(
    db_conn: psycopg.Connection[Any],
    monkeypatch: pytest.MonkeyPatch,
    request: pytest.FixtureRequest,
) -> None:
    ws, admin = make_workspace(db_conn, "i287-source-doc")
    fields = _source_fields(ws, admin, "site_search")
    created = services.save_source(db_conn, name="Feed news", **fields)
    url = f"https://{fields['domain']}/2026/11/03/story"
    second = after_first_read(
        monkeypatch,
        request,
        "lock_source",
        db_conn,
        lambda other: db.upsert_document(
            other,
            workspace_id=ws,
            source_id=created["id"],
            url=url,
            canonical_url=url,
            title="Story",
            date_status="verified",
            fetch_status="ok",
        ),
        lock_timeout="5s",
    )
    services.save_source(db_conn, name="Feed news daily", source_id=created["id"], **fields)
    assert second.finish() is None


def _is_edit(payload: dict[str, Any]) -> bool:
    return bool(payload["after"]["name"] == "Feed news daily")


def _webhook_setup(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APP_ENCRYPTION_KEY", Fernet.generate_key().decode())
    monkeypatch.setattr("engine.safe_http.resolve_and_validate_host", lambda host: None)


def _save(
    conn: psycopg.Connection[Any], ws: uuid.UUID, admin: uuid.UUID, types: list[str], **extra: Any
) -> dict[str, Any]:
    return services.save_subscription(
        conn,
        workspace_id=ws,
        user_id=admin,
        url=HOOK,
        event_types=types,
        is_production=False,
        **extra,
    )


def _webhook_updates(conn: psycopg.Connection[Any], ws: uuid.UUID) -> list[dict[str, Any]]:
    payloads = _events(conn, ws, "settings.changed", "webhook")
    return [p for p in payloads if p["before"] is not None and p["after"] is not None]


def _original(sub_id: uuid.UUID) -> dict[str, Any]:
    return {
        "id": str(sub_id),
        "url": "https://hooks.example.com",
        "event_types": ["topic.decided"],
        "enabled": True,
    }


def _overlapped_webhook(
    conn: psycopg.Connection[Any],
    monkeypatch: pytest.MonkeyPatch,
    request: pytest.FixtureRequest,
    prefix: str,
) -> tuple[uuid.UUID, uuid.UUID, uuid.UUID, SecondWriter]:
    """A subscription, and a second save that starts after the first write has read it."""
    _webhook_setup(monkeypatch)
    ws, admin = make_workspace(conn, prefix)
    sub_id = _save(conn, ws, admin, ["topic.decided"])["id"]
    second = after_first_read(
        monkeypatch,
        request,
        "get_webhook_subscription",
        conn,
        lambda other: _save(other, ws, admin, ["draft.approved"], subscription_id=sub_id),
    )
    return ws, admin, sub_id, second


def test_webhook_save_records_the_row_it_replaced(
    db_conn: psycopg.Connection[Any],
    monkeypatch: pytest.MonkeyPatch,
    request: pytest.FixtureRequest,
) -> None:
    ws, admin, sub_id, second = _overlapped_webhook(db_conn, monkeypatch, request, "i287-hook-save")
    _save(db_conn, ws, admin, ["run.completed"], subscription_id=sub_id)
    assert second.finish() is None
    assert_before_chain(_webhook_updates(db_conn, ws), _original(sub_id))


def test_webhook_delete_records_the_row_it_removed(
    db_conn: psycopg.Connection[Any],
    monkeypatch: pytest.MonkeyPatch,
    request: pytest.FixtureRequest,
) -> None:
    ws, admin, sub_id, second = _overlapped_webhook(
        db_conn, monkeypatch, request, "i287-hook-delete"
    )
    assert services.delete_subscription(
        db_conn, workspace_id=ws, subscription_id=sub_id, user_id=admin
    )
    error = second.finish()
    assert error is None or (isinstance(error, ValueError) and "not found" in str(error))
    updates = _webhook_updates(db_conn, ws)
    deletes = [p for p in _events(db_conn, ws, "settings.changed", "webhook") if p["after"] is None]
    assert len(deletes) == 1
    expected = updates[0]["after"] if updates else _original(sub_id)
    assert deletes[0]["before"] == expected


def test_an_event_is_delivered_while_a_webhook_save_holds_its_row(
    db_conn: psycopg.Connection[Any],
    monkeypatch: pytest.MonkeyPatch,
    request: pytest.FixtureRequest,
) -> None:
    _webhook_setup(monkeypatch)
    ws, admin = make_workspace(db_conn, "i287-hook-lock")
    sub_id = _save(db_conn, ws, admin, ["settings.changed"])["id"]
    second = after_first_read(
        monkeypatch,
        request,
        "get_webhook_subscription",
        db_conn,
        lambda other: services.set_workspace_color(
            other, workspace_id=ws, user_id=admin, color="#0f766e"
        ),
        lock_timeout="5s",
    )
    _save(db_conn, ws, admin, ["settings.changed"], subscription_id=sub_id)
    assert second.finish() is None


def test_capability_save_records_the_list_it_replaced(
    db_conn: psycopg.Connection[Any],
    monkeypatch: pytest.MonkeyPatch,
    request: pytest.FixtureRequest,
) -> None:
    ws, admin = make_workspace(db_conn, "i287-caps")
    services.set_enabled_capabilities(
        db_conn, workspace_id=ws, user_id=admin, enabled_capabilities=[]
    )
    second = after_first_read(
        monkeypatch,
        request,
        "get_workspace_config",
        db_conn,
        lambda other: services.set_enabled_capabilities(
            other, workspace_id=ws, user_id=admin, enabled_capabilities=["editorial-pipeline"]
        ),
    )
    services.set_enabled_capabilities(
        db_conn, workspace_id=ws, user_id=admin, enabled_capabilities=["seo-audit"]
    )
    assert second.finish() is None
    payloads = _events(db_conn, ws, "workspace.capabilities_updated", "workspace")
    updates = [p for p in payloads if p["after"] != ORIGINAL_CAPS]
    assert_before_chain(updates, ORIGINAL_CAPS)
