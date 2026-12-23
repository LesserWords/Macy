"""Red tests for #288: a re-pointed app link tells each previous parent."""

from __future__ import annotations

import uuid
from typing import Any

import psycopg
import pytest

from engine import db, services
from tests import test_m18_05_integration_inheritance as inherit
from tests.concurrency import after_first_read
from tests.test_m18_05_integration_inheritance import _link, _workspace

family = inherit.family


def _parent(
    conn: psycopg.Connection[Any], fam: dict[str, Any], prefix: str, ports: tuple[str, ...]
) -> uuid.UUID:
    """A workspace of the family's owner that lends a fake app on each of `ports`."""
    ws, _slug = _workspace(conn, prefix)
    db.create_membership(conn, workspace_id=ws, user_id=fam["user"], role="owner")
    for port in ports:
        extra: dict[str, Any] = {}
        if port == "llm":
            extra = {
                "settings": {"model_name": "second-model"},
                "secrets": {"api_key": "sk-second-secret-1"},
            }
        services.save_integration(
            conn, workspace_id=ws, user_id=fam["user"], port=port, plugin="fake", **extra
        )
    return ws


def _link_events(conn: psycopg.Connection[Any], ws: uuid.UUID) -> list[dict[str, Any]]:
    rows = db.list_events(conn, workspace_id=ws, event_type="settings.changed")
    return [r["payload"] for r in rows if r["entity_type"] == "integration_link"]


def _cleared(conn: psycopg.Connection[Any], ws: uuid.UUID) -> list[dict[str, Any]]:
    return [p for p in _link_events(conn, ws) if "cleared" in p]


def _point(
    conn: psycopg.Connection[Any], fam: dict[str, Any], parent: uuid.UUID, port: str | None
) -> dict[str, list[str]]:
    return services.set_integration_parent(
        conn,
        workspace_id=fam["child"],
        user_id=fam["user"],
        parent_workspace_id=parent,
        port=port,
    )


def test_repoint_tells_the_previous_parent(
    db_conn: psycopg.Connection[Any], family: dict[str, Any]
) -> None:
    child = family["child"]
    _link(db_conn, family, port="llm")
    parent_b = _parent(db_conn, family, "i288-parent-b", ("llm",))
    _point(db_conn, family, parent_b, "llm")
    payloads = _link_events(db_conn, family["parent"])
    cleared = {"child_workspace_id": str(child), "ports": [], "cleared": ["llm"]}
    assert payloads.count(cleared) == 1
    assert all(str(parent_b) not in str(p) for p in payloads)


def test_two_repoints_at_once_tell_each_replaced_parent(
    db_conn: psycopg.Connection[Any],
    family: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
    request: pytest.FixtureRequest,
) -> None:
    _link(db_conn, family, port="llm")
    parent_b = _parent(db_conn, family, "i288-two-b", ("llm",))
    parent_c = _parent(db_conn, family, "i288-two-c", ("llm",))
    second = after_first_read(
        monkeypatch,
        request,
        "upsert_integration_link",
        db_conn,
        lambda other: _point(other, family, parent_c, "llm"),
    )
    _point(db_conn, family, parent_b, "llm")
    assert second.finish() is None
    assert len(_cleared(db_conn, family["parent"])) == 1
    assert len(_cleared(db_conn, parent_b)) == 1
    child_events = _link_events(db_conn, family["child"])
    to_c = [p for p in child_events if p.get("parent_workspace_id") == str(parent_c)]
    assert [p["previous"] for p in to_c] == [{"llm": str(parent_b)}]


def test_each_previous_parent_hears_only_about_its_port(
    db_conn: psycopg.Connection[Any], family: dict[str, Any]
) -> None:
    child = family["child"]
    parent_a = family["parent"]
    parent_b = _parent(db_conn, family, "i288-ports-b", ("news_search",))
    parent_c = _parent(db_conn, family, "i288-ports-c", ("llm", "news_search"))
    _link(db_conn, family, port="llm")
    _point(db_conn, family, parent_b, "news_search")
    _point(db_conn, family, parent_c, None)
    assert _cleared(db_conn, parent_a) == [
        {"child_workspace_id": str(child), "ports": [], "cleared": ["llm"]}
    ]
    assert _cleared(db_conn, parent_b) == [
        {"child_workspace_id": str(child), "ports": [], "cleared": ["news_search"]}
    ]
