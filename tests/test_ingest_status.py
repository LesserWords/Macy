"""#296: a document that Macy did not fetch says so, and Gate 2 only warns about it."""

from __future__ import annotations

from typing import Any

import psycopg

from engine import db, services
from tests.test_m11_03_adapt_surfaces import _FISCAL_SOURCE, _adapt, _seed_vertical


def test_ingested_doc_not_fetched(db_conn: psycopg.Connection[Any]) -> None:
    _, ws, owner = _seed_vertical(db_conn)

    out = services.ingest_external_research(
        db_conn,
        workspace_id=ws,
        user_id=owner,
        topic="Fiscal",
        documents=[_FISCAL_SOURCE],
    )

    doc = db.get_document(db_conn, workspace_id=ws, document_id=out["document_ids"][0])
    assert doc is not None
    assert (doc["fetch_status"], doc["date_status"], doc["published_at"]) == (
        "not_fetched",
        "unverified",
        None,
    )
    assert out["entry_warnings"] == []


def test_gate2_warns_and_passes(db_conn: psycopg.Connection[Any]) -> None:
    _, ws, owner = _seed_vertical(db_conn)

    out = _adapt(db_conn, ws, owner, [_FISCAL_SOURCE])

    assert out["verdict"] == "PASS"
    assert out["status"] == "pass"
    warnings = [f for f in out["findings"] if f["criterion"] == "sources_checked_by_macy"]
    assert [f["severity"] for f in warnings] == ["minor"]
    assert "https://example.org/fiscal-guide" in warnings[0]["detail"]
    assert not {f["criterion"] for f in out["findings"]} & {
        "source_freshness",
        "cited_urls_fetched",
    }
