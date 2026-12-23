"""Red test for #283: a capability save writes only its own config key."""

from __future__ import annotations

import uuid
from typing import Any

import psycopg
import pytest

from engine import db, services
from tests.concurrency import after_first_read, make_workspace


def test_config_key_write_for_an_unknown_workspace_is_refused(
    db_conn: psycopg.Connection[Any],
) -> None:
    with pytest.raises(ValueError, match="not found"):
        db.set_workspace_config_key(
            db_conn, workspace_id=uuid.uuid4(), key="color", value="#0f766e"
        )


def test_capability_save_keeps_a_colour_saved_during_it(
    db_conn: psycopg.Connection[Any],
    monkeypatch: pytest.MonkeyPatch,
    request: pytest.FixtureRequest,
) -> None:
    ws, admin = make_workspace(db_conn, "i283-config")
    second = after_first_read(
        monkeypatch,
        request,
        "get_workspace_config",
        db_conn,
        lambda other: services.set_workspace_color(
            other, workspace_id=ws, user_id=admin, color="#0f766e"
        ),
    )
    saved = services.set_enabled_capabilities(
        db_conn, workspace_id=ws, user_id=admin, enabled_capabilities=["seo-audit"]
    )
    assert second.finish() is None
    assert saved == ["core-compliance", "seo-audit"]
    config = db.get_workspace_config(db_conn, workspace_id=ws)
    assert config is not None
    assert config.get("color") == "#0f766e"
    assert config.get("enabled_capabilities") == ["core-compliance", "seo-audit"]
