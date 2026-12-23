"""#296: a document that Macy did not fetch says so, and Gate 2 only warns about it."""

from __future__ import annotations

import uuid
from typing import Any

import psycopg

from engine import db, services
from engine.contracts import Finding, QualityReport
from engine.quality.evaluate import determine_revision_route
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


def _adapted_draft_to_judge(
    db_conn: psycopg.Connection[Any],
) -> tuple[uuid.UUID, uuid.UUID, uuid.UUID]:
    """Return (workspace, owner, draft that cites an ingested source, not yet evaluated)."""
    _, ws, owner = _seed_vertical(db_conn)
    draft_id = _adapt(db_conn, ws, owner, [_FISCAL_SOURCE])["draft_id"]
    db_conn.execute("UPDATE drafts SET status = 'draft' WHERE id = %s", (draft_id,))
    db_conn.commit()
    return ws, owner, draft_id


def _judge(**_kwargs: Any) -> QualityReport:
    """A judge that scores low and has one small remark about the text."""
    remark = Finding(criterion="tone", severity="minor", detail="Tone.", responsible_module="write")
    return QualityReport(verdict="PASS", score=65.0, findings=[remark])


def test_gate2_warning_does_not_change_the_verdict(db_conn: psycopg.Connection[Any]) -> None:
    ws, owner, draft_id = _adapted_draft_to_judge(db_conn)

    out = services.evaluate_draft(
        db_conn, workspace_id=ws, draft_id=draft_id, user_id=owner, llm_evaluator=_judge
    )

    assert out["draft"]["status"] == "revision"
    assert out["report"].verdict == "REVISION"
    assert determine_revision_route(out["report"]) == "write"
    warning = next(f for f in out["report"].findings if f.criterion == "sources_checked_by_macy")
    assert "no date" in warning.detail


def _echoing_judge(**_kwargs: Any) -> QualityReport:
    """A judge that repeats the source warning as its own critical finding."""
    echo = Finding(
        criterion="sources_checked_by_macy",
        severity="critical",
        detail="Unchecked.",
        responsible_module="research",
    )
    return QualityReport(verdict="PASS", score=90.0, findings=[echo])


def test_judge_cannot_raise_the_source_warning(db_conn: psycopg.Connection[Any]) -> None:
    ws, owner, draft_id = _adapted_draft_to_judge(db_conn)

    out = services.evaluate_draft(
        db_conn,
        workspace_id=ws,
        draft_id=draft_id,
        user_id=owner,
        llm_evaluator=_echoing_judge,
        offline=True,
    )

    assert out["report"].verdict == "PASS"
    warnings = [f for f in out["report"].findings if f.criterion == "sources_checked_by_macy"]
    assert [f.severity for f in warnings] == ["minor"]
    assert "https://example.org/fiscal-guide" in warnings[0].detail
