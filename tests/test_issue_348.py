"""#348: documents of the ingest before #296 say that Macy did not fetch or date them."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

import psycopg
import pytest
from psycopg.rows import dict_row

from engine import cli, db, services
from tests.test_ingest_status import _adapted_draft_to_judge, _judge
from tests.test_issue_330 import _copy
from tests.test_issue_349 import OLD, PAGE, REAL_DATE, _new_ingest, _old_ingest
from tests.test_m11_03_adapt_surfaces import _seed_vertical


def _rows(conn: psycopg.Connection[Any], *workspaces: uuid.UUID) -> dict[uuid.UUID, dict[str, Any]]:
    """Every column of every document of the workspaces."""
    with conn.cursor(row_factory=dict_row) as cur:
        rows = cur.execute(
            "SELECT * FROM documents WHERE workspace_id = ANY(%s)", (list(workspaces),)
        ).fetchall()
    conn.commit()
    return {row["id"]: row for row in rows}


@pytest.mark.parametrize(
    ("fields", "date"),
    [({}, None), ({"published_at": REAL_DATE}, REAL_DATE)],
    ids=["ingest time", "caller date"],
)
def test_an_old_row_is_corrected_once(
    db_conn: psycopg.Connection[Any], fields: dict[str, Any], date: datetime | None
) -> None:
    """Only the three marks change, and a second run finds nothing."""
    _, ws, _ = _seed_vertical(db_conn)
    old = _old_ingest(db_conn, ws, PAGE, **fields)
    before = _rows(db_conn, ws)

    first = services.correct_ingested_documents(db_conn, workspace_id=ws, apply=True)

    assert [c["document_id"] for c in first["corrected"]] == [old]
    after = _rows(db_conn, ws)
    assert after[old] == {
        **before[old],
        "fetch_status": "not_fetched",
        "date_status": "unverified",
        "published_at": date,
    }
    second = services.correct_ingested_documents(db_conn, workspace_id=ws, apply=True)
    assert second["corrected"] == []
    assert _rows(db_conn, ws) == after


def test_gate2_warns_about_a_corrected_source(db_conn: psycopg.Connection[Any]) -> None:
    ws, owner, draft_id = _adapted_draft_to_judge(db_conn)
    db_conn.execute(
        "UPDATE documents SET fetch_status = 'ok', date_status = 'verified', "
        "published_at = fetched_at WHERE workspace_id = %s",
        (ws,),
    )
    db_conn.commit()

    services.correct_ingested_documents(db_conn, workspace_id=ws, apply=True)
    out = services.evaluate_draft(
        db_conn, workspace_id=ws, draft_id=draft_id, user_id=owner, llm_evaluator=_judge
    )

    findings = {f.criterion: f for f in out["report"].findings}
    assert "sources_checked_by_macy" in findings
    warning = findings["sources_checked_by_macy"]
    assert warning.severity == "minor"
    assert "https://example.org/fiscal-guide (no date)" in warning.detail
    assert not {"cited_urls_fetched", "source_freshness"} & findings.keys()


def _fetched_then_ingested(
    conn: psycopg.Connection[Any], ws: uuid.UUID, address: str, **trace: Any
) -> uuid.UUID:
    """Before #295 an ingest replaced a fetched page; only its source and its hash stayed."""
    _copy(conn, ws, address, meta={"site_name": "Example"}, **trace)
    return _old_ingest(conn, ws, address)


def test_only_old_ingested_rows_of_the_workspace_change(db_conn: psycopg.Connection[Any]) -> None:
    """The last writer counts: a source or a hash does not make the text of a caller fetched."""
    other_ws, ws, owner = _seed_vertical(db_conn)
    source = db.create_source(
        db_conn,
        workspace_id=ws,
        industry_pack="general",
        name="Example",
        domain="example.org",
        url="https://example.org",
        feed_url="https://example.org/feed",
        fetch_mode="feed",
        tier=1,
        role="news",
        locales=["en-US"],
        topics=[],
    )
    old = _old_ingest(db_conn, ws, OLD)
    _new_ingest(db_conn, ws, owner, REAL_DATE)
    _old_ingest(db_conn, ws, "https://example.org/fetched", meta={"site_name": "Example"})
    sourced = _fetched_then_ingested(
        db_conn, ws, "https://example.org/from-source", source_id=source["id"]
    )
    hashed = _fetched_then_ingested(db_conn, ws, "https://example.org/hashed", content_hash=b"page")
    _copy(db_conn, ws, "https://example.org/blocked", fetch_status="blocked")
    foreign = _old_ingest(db_conn, other_ws, OLD)
    before = _rows(db_conn, ws, other_ws)

    out = services.correct_ingested_documents(db_conn, workspace_id=ws, apply=True)

    after = _rows(db_conn, ws, other_ws)
    assert {i for i in before if after[i] != before[i]} == {old, sourced, hashed}
    assert {c["document_id"]: c["fetched_before"] for c in out["corrected"]} == {
        old: False,
        sourced: True,
        hashed: True,
    }

    everywhere = services.correct_ingested_documents(db_conn)["corrected"]
    found = [c["document_id"] for c in everywhere if c["workspace_id"] in (ws, other_ws)]
    assert found == [foreign]


def test_an_unknown_workspace_is_refused(db_conn: psycopg.Connection[Any]) -> None:
    unknown = uuid.uuid4()
    with pytest.raises(ValueError, match=f"Workspace {unknown} not found"):
        services.correct_ingested_documents(db_conn, workspace_id=unknown, apply=True)


def test_cli_lists_first_and_writes_with_apply(
    db_conn: psycopg.Connection[Any], capsys: pytest.CaptureFixture[str]
) -> None:
    _, ws, _ = _seed_vertical(db_conn)
    undated = _old_ingest(db_conn, ws, OLD)
    dated = _old_ingest(db_conn, ws, PAGE, published_at=REAL_DATE)
    hashed = _fetched_then_ingested(db_conn, ws, "https://example.org/hashed", content_hash=b"page")
    before = _rows(db_conn, ws)

    assert cli.main(["correct-ingested-documents", "--workspace-id", str(ws)]) == 0
    out = capsys.readouterr().out
    line = f"Correct: workspace {ws}, document"
    invented = before[undated]["published_at"].date()
    assert f"{line} {undated}, {OLD}, 'Page': date {invented} removed\n" in out
    assert f"{line} {dated}, {PAGE}, 'Page': date 2026-11-02 kept\n" in out
    marked = [row for row in out.splitlines() if row.endswith(", fetched before the ingest")]
    assert [str(hashed) in row for row in marked] == [True]
    assert "Dry run, nothing changed: 3 corrected." in out
    assert _rows(db_conn, ws) == before

    assert cli.main(["correct-ingested-documents", "--workspace-id", str(ws), "--apply"]) == 0
    assert "Done: 3 corrected." in capsys.readouterr().out
    assert {r["fetch_status"] for r in _rows(db_conn, ws).values()} == {"not_fetched"}


def test_the_merge_list_shows_the_corrected_marks(db_conn: psycopg.Connection[Any]) -> None:
    """The correction runs first, so a person reads true marks in the list of copies."""
    _, ws, _ = _seed_vertical(db_conn)
    removed, kept = _old_ingest(db_conn, ws, OLD), _old_ingest(db_conn, ws, PAGE)

    services.correct_ingested_documents(db_conn, workspace_id=ws, apply=True)
    merged = services.merge_duplicate_documents(db_conn, workspace_id=ws)["merged"]

    assert [(m["removed"]["id"], m["kept"]["id"]) for m in merged] == [(removed, kept)]
    assert {m[role]["fetch_status"] for m in merged for role in ("removed", "kept")} == {
        "not_fetched"
    }
