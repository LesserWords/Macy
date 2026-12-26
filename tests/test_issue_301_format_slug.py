"""An unknown or invalid format pack stops the brief and the writer (issue #301)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import psycopg
import pytest

from engine import db, services
from engine.integrations.fakes import FakeLLM
from engine.production import write
from tests.test_brief import _setup_approved_opportunity_env
from tests.test_writer import _seed_workspace_and_brief


def _overlay_format_pack(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, slug: str, yaml_text: str
) -> None:
    """Put a format pack directory first in the pack search path."""
    monkeypatch.delenv("MACY_PACKS_DIR", raising=False)
    monkeypatch.setenv("MACY_CONTEXT_DIR", str(tmp_path / "ctx"))
    pack_dir = tmp_path / "ctx" / "packs" / "formats" / slug
    pack_dir.mkdir(parents=True)
    (pack_dir / "format.yaml").write_text(yaml_text, encoding="utf-8")


def test_mcp_brief_with_an_unknown_format_is_refused(db_conn: psycopg.Connection[Any]) -> None:
    env = _setup_approved_opportunity_env(db_conn, "i301a")

    with pytest.raises(ValueError, match="blogg") as exc_info:
        services.get_or_create_mcp_brief(
            db_conn,
            workspace_id=env["workspace_id"],
            opportunity_id=env["opportunity"]["id"],
            user_id=env["user_id"],
            offline=True,
            format_slug="blogg",
        )

    message = str(exc_info.value)
    assert "blog-short" in message
    assert "blog-long" in message
    stored = db.get_latest_brief_for_opportunity(
        db_conn, workspace_id=env["workspace_id"], opportunity_id=env["opportunity"]["id"]
    )
    assert stored is None


def test_an_invalid_format_pack_stops_the_brief(
    db_conn: psycopg.Connection[Any], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _overlay_format_pack(tmp_path, monkeypatch, "broken-fmt", "name: Broken\nslug: broken-fmt\n")
    env = _setup_approved_opportunity_env(db_conn, "i301b")

    with pytest.raises(ValueError, match="broken-fmt.*min_words"):
        services.get_or_create_mcp_brief(
            db_conn,
            workspace_id=env["workspace_id"],
            opportunity_id=env["opportunity"]["id"],
            user_id=env["user_id"],
            offline=True,
            format_slug="broken-fmt",
        )

    stored = db.get_latest_brief_for_opportunity(
        db_conn, workspace_id=env["workspace_id"], opportunity_id=env["opportunity"]["id"]
    )
    assert stored is None


def test_writing_from_a_brief_with_an_unknown_format_is_refused(
    db_conn: psycopg.Connection[Any],
) -> None:
    seeded = _seed_workspace_and_brief(db_conn)
    brief_id = seeded["brief_row"]["id"]
    db_conn.execute(
        "UPDATE briefs SET payload = jsonb_set(payload, '{format}', to_jsonb(%s::text)) "
        "WHERE id = %s",
        ("blogg", brief_id),
    )

    with pytest.raises(ValueError, match="blogg"):
        write(
            brief_id,
            conn=db_conn,
            workspace_id=seeded["workspace_id"],
            actor_user_id=seeded["user_id"],
            offline=True,
            llm_adapter=FakeLLM(),
        )

    stored = db.get_latest_draft_for_brief(
        db_conn, workspace_id=seeded["workspace_id"], brief_id=brief_id
    )
    assert stored is None
