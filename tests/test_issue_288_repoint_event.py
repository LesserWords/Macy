"""Red test for #288: a re-pointed app link tells the previous parent."""

from __future__ import annotations

from typing import Any

import psycopg

from engine import db, services
from tests import test_m18_05_integration_inheritance as inherit
from tests.test_m18_05_integration_inheritance import _link, _workspace

family = inherit.family


def test_repoint_tells_the_previous_parent(
    db_conn: psycopg.Connection[Any], family: dict[str, Any]
) -> None:
    child = family["child"]
    _link(db_conn, family, port="llm")
    parent_b, _slug = _workspace(db_conn, "i288-parent-b")
    db.create_membership(db_conn, workspace_id=parent_b, user_id=family["user"], role="owner")
    services.save_integration(
        db_conn,
        workspace_id=parent_b,
        user_id=family["user"],
        port="llm",
        plugin="fake",
        settings={"model_name": "second-model"},
        secrets={"api_key": "sk-second-secret-1"},
    )
    services.set_integration_parent(
        db_conn,
        workspace_id=child,
        user_id=family["user"],
        parent_workspace_id=parent_b,
        port="llm",
    )
    rows = db.list_events(db_conn, workspace_id=family["parent"], event_type="settings.changed")
    payloads = [r["payload"] for r in rows if r["entity_type"] == "integration_link"]
    cleared = {"child_workspace_id": str(child), "ports": [], "cleared": ["llm"]}
    assert payloads.count(cleared) == 1
    assert all(str(parent_b) not in str(p) for p in payloads)
