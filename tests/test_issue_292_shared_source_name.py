"""Red test for #292: scoring names the source of a record when the source is shared."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

import psycopg

from engine import db
from engine.strategy.score import _fetch_verified_records_for_scoring
from tests.run_seed import seed_run


def test_scoring_names_a_shared_source(db_conn: psycopg.Connection[Any]) -> None:
    tag = uuid.uuid4().hex[:8]
    seeded = seed_run(db_conn, industry_pack=f"pack-292-{tag}")
    ws_id = seeded["workspace_id"]
    run_id = seeded["run"]["id"]
    domain = f"shared-292-{tag}.example.com"
    source = db.upsert_pack_source(
        db_conn,
        industry_pack=f"pack-292-{tag}",
        name="Shared Gazette 292",
        domain=domain,
        url=f"https://{domain}/",
        feed_url=None,
        fetch_mode="site_search",
        tier=1,
        role="news",
        locales=["pt-BR"],
        topics=[],
    )
    assert source["workspace_id"] is None
    doc = db.upsert_document(
        db_conn,
        workspace_id=ws_id,
        source_id=source["id"],
        url=f"https://{domain}/2026/11/03/story",
        canonical_url=f"https://{domain}/2026/11/03/story",
        title="Shared story",
        date_status="verified",
        fetch_status="ok",
        published_at=datetime(2026, 11, 3, tzinfo=UTC),
    )
    db.upsert_research_record(
        db_conn,
        workspace_id=ws_id,
        run_id=run_id,
        document_id=doc["id"],
        status="extracted",
        schema_version=1,
        payload={},
    )
    rows = _fetch_verified_records_for_scoring(db_conn, ws_id, run_id)
    assert [row["source"] for row in rows] == ["Shared Gazette 292"]
