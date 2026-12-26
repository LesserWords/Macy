"""A run stores the version of the packs it used (issue #303)."""

from __future__ import annotations

import re
import uuid
from pathlib import Path
from typing import Any

import psycopg
import pytest

from engine import db, scheduler, services
from tests.test_scheduler import _setup_test_env

_HEX_64 = re.compile(r"[0-9a-f]{64}")


def _use_overlay(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.delenv("MACY_PACKS_DIR", raising=False)
    monkeypatch.setenv("MACY_CONTEXT_DIR", str(tmp_path / "ctx"))
    return tmp_path / "ctx" / "packs"


def _write_industry_file(packs: Path, text: str) -> None:
    pack_dir = packs / "industries" / "general"
    pack_dir.mkdir(parents=True, exist_ok=True)
    (pack_dir / "profile.yaml").write_text(
        "name: General\nslug: general\nmarket: US\nlocales:\n  - en-US\n"
        "description: Overlay general pack\n",
        encoding="utf-8",
    )
    (pack_dir / "audience.md").write_text(text, encoding="utf-8")


def _write_format_file(packs: Path, max_words: int) -> None:
    pack_dir = packs / "formats" / "blog-short"
    pack_dir.mkdir(parents=True, exist_ok=True)
    (pack_dir / "format.yaml").write_text(
        f"name: Blog short\nslug: blog-short\nmin_words: 300\nmax_words: {max_words}\n"
        "structure:\n  - title\n  - body\n",
        encoding="utf-8",
    )


def _stored_version(conn: psycopg.Connection[Any]) -> str:
    _slug, ws_id, _user_id, camp_id = _setup_test_env(conn)
    run_id = scheduler.trigger_campaign_run(
        conn, workspace_id=ws_id, campaign_id=camp_id, trigger="scheduled"
    )
    row = db.get_run(conn, workspace_id=ws_id, run_id=run_id)
    assert row is not None
    return str(row["pack_version"])


def test_runs_before_and_after_a_pack_change_store_different_versions(
    db_conn: psycopg.Connection[Any], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    packs = _use_overlay(tmp_path, monkeypatch)
    _write_industry_file(packs, "# Audience one\n")
    first = _stored_version(db_conn)
    _write_industry_file(packs, "# Audience two\n")
    second = _stored_version(db_conn)

    assert first != second
    assert _HEX_64.fullmatch(first)
    assert _HEX_64.fullmatch(second)


def test_a_format_pack_change_changes_the_run_version(
    db_conn: psycopg.Connection[Any], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    packs = _use_overlay(tmp_path, monkeypatch)
    _write_format_file(packs, 900)
    first = _stored_version(db_conn)
    _write_format_file(packs, 1200)
    second = _stored_version(db_conn)

    assert first != second
    assert _HEX_64.fullmatch(first)
    assert _HEX_64.fullmatch(second)


def test_an_ad_hoc_run_records_the_pack_version(db_conn: psycopg.Connection[Any]) -> None:
    _slug, ws_id, user_id, camp_id = _setup_test_env(db_conn)
    scheduled_id = scheduler.trigger_campaign_run(
        db_conn, workspace_id=ws_id, campaign_id=camp_id, trigger="scheduled"
    )
    adhoc_id = services._create_completed_adhoc_run(db_conn, workspace_id=ws_id, user_id=user_id)

    scheduled = db.get_run(db_conn, workspace_id=ws_id, run_id=uuid.UUID(str(scheduled_id)))
    adhoc = db.get_run(db_conn, workspace_id=ws_id, run_id=uuid.UUID(str(adhoc_id)))
    assert scheduled is not None
    assert adhoc is not None
    assert adhoc["pack_version"] != "v1"
    assert _HEX_64.fullmatch(str(adhoc["pack_version"]))
    assert adhoc["pack_version"] == scheduled["pack_version"]
