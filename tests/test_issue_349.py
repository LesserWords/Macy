"""#349: the clean-up merges documents of the older ingest and never drops facts."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import psycopg
import pytest

from engine import cli, db, services
from tests.test_issue_330 import FULL, _copy
from tests.test_m11_03_adapt_surfaces import _ids, _seed_vertical

OLD = "https://example.org/page?utm_source=mail"
PAGE = "https://example.org/page"
REAL_DATE = datetime(2026, 11, 2, tzinfo=UTC)


def _old_ingest(
    conn: psycopg.Connection[Any], ws: uuid.UUID, address: str, **fields: Any
) -> uuid.UUID:
    """A row as the ingest before #296 wrote it: fetched, verified, dated now, no details."""
    conn.commit()  # `fetched_at` is the start of the transaction
    row = {"date_status": "verified", "published_at": datetime.now(UTC), **fields}
    doc = _copy(conn, ws, address, **row)
    conn.commit()
    return doc


def _new_ingest(
    conn: psycopg.Connection[Any], ws: uuid.UUID, owner: uuid.UUID, date: datetime | None
) -> uuid.UUID:
    spec = {"title": "Page", "url": PAGE, "summary": FULL, "published_at": date}
    out = services.ingest_external_research(
        conn, workspace_id=ws, user_id=owner, topic="Page", documents=[spec]
    )
    return uuid.UUID(str(out["document_ids"][0]))


def test_two_old_rows_become_one(db_conn: psycopg.Connection[Any]) -> None:
    """Each row holds its own ingest time as the date: that is no date."""
    _, ws, _ = _seed_vertical(db_conn)
    old = _old_ingest(db_conn, ws, OLD)
    kept = _old_ingest(db_conn, ws, PAGE)

    dry = services.merge_duplicate_documents(db_conn, workspace_id=ws)
    assert [(m["removed"]["id"], m["kept"]["id"]) for m in dry["merged"]] == [(old, kept)]
    assert _ids(db_conn, "documents", ws) == {old, kept}

    services.merge_duplicate_documents(db_conn, workspace_id=ws, apply=True)
    assert _ids(db_conn, "documents", ws) == {kept}


@pytest.mark.parametrize("dated_first", [True, False], ids=["dated first", "dated last"])
def test_the_dated_copy_stays_in_any_order(
    db_conn: psycopg.Connection[Any], dated_first: bool
) -> None:
    """No copy has the canonical address: the one with a real date stays, not the older row."""
    _, ws, _ = _seed_vertical(db_conn)
    rows = [
        (OLD, {"published_at": REAL_DATE}),
        ("https://example.org/page?utm_source=chat", {}),
    ]
    docs = {
        address: _old_ingest(db_conn, ws, address, **fields)
        for address, fields in (rows if dated_first else reversed(rows))
    }

    out = services.merge_duplicate_documents(db_conn, workspace_id=ws, apply=True)

    assert out["skipped"] == []
    assert _ids(db_conn, "documents", ws) == {docs[OLD]}


@pytest.mark.parametrize("date", [None, REAL_DATE], ids=["no date", "same date"])
def test_an_old_row_gives_way_to_a_new_ingest(
    db_conn: psycopg.Connection[Any], date: datetime | None
) -> None:
    """`ok` and `verified` on an old row are no better than what a new ingest stores."""
    _, ws, owner = _seed_vertical(db_conn)
    _old_ingest(db_conn, ws, OLD, **({"published_at": date} if date else {}))
    kept = _new_ingest(db_conn, ws, owner, date)

    services.merge_duplicate_documents(db_conn, workspace_id=ws, apply=True)

    assert _ids(db_conn, "documents", ws) == {kept}


@pytest.mark.parametrize(
    "fields",
    [
        {"published_at": REAL_DATE},
        {"published_at": datetime.now(UTC) - timedelta(hours=1)},
        {"meta": {"site_name": "Example"}},
        {"content_hash": b"page"},
    ],
    ids=["caller date", "date of today", "fetched page", "fetched, then ingested"],
)
def test_a_real_date_is_never_dropped(
    db_conn: psycopg.Connection[Any], fields: dict[str, Any]
) -> None:
    """Only the ingest time of an old ingested row counts as no date."""
    _, ws, _ = _seed_vertical(db_conn)
    old = _old_ingest(db_conn, ws, OLD, **fields)
    kept = _copy(db_conn, ws, PAGE, meta={"site_name": "Example"})
    db_conn.commit()

    out = services.merge_duplicate_documents(db_conn, workspace_id=ws, apply=True)

    assert _ids(db_conn, "documents", ws) == {old, kept}
    assert [s["reason"] for s in out["skipped"]] == [
        "the removed copy has a better or another date"
    ]


def test_a_fetched_page_does_not_give_way_to_an_old_row(db_conn: psycopg.Connection[Any]) -> None:
    _, ws, _ = _seed_vertical(db_conn)
    fetched = _copy(db_conn, ws, OLD, meta={"site_name": "Example"})
    kept = _old_ingest(db_conn, ws, PAGE)

    out = services.merge_duplicate_documents(db_conn, workspace_id=ws, apply=True)

    assert _ids(db_conn, "documents", ws) == {fetched, kept}
    assert [s["reason"] for s in out["skipped"]] == ["the removed copy has a better fetch status"]


def _two_records_of_one_run(
    conn: psycopg.Connection[Any], removed: dict[str, Any], kept: dict[str, Any]
) -> tuple[uuid.UUID, set[uuid.UUID]]:
    """One run read both copies of a page; both records are usable."""
    _, ws, owner = _seed_vertical(conn)
    docs = [_copy(conn, ws, OLD), _copy(conn, ws, PAGE)]
    run = services.ingest_external_research(
        conn, workspace_id=ws, user_id=owner, topic="Other", documents=[{"title": "Other"}]
    )
    for doc, payload in zip(docs, (removed, kept), strict=True):
        db.upsert_research_record(
            conn,
            workspace_id=ws,
            run_id=run["run_id"],
            document_id=doc,
            status="extracted",
            schema_version=1,
            payload=payload,
        )
    conn.commit()
    return ws, set(docs)


BOTH = {"summary": "Till and tax.", "facts": ["One.", "Two."], "entities": ["Till", "Tax"]}


@pytest.mark.parametrize(
    "removed",
    [
        {**BOTH, "facts": ["One.", "Three."]},
        {**BOTH, "summary": "Only here."},
        {**BOTH, "entities": ["Till", "Bank"]},
    ],
    ids=["facts", "summary", "entities"],
)
def test_other_facts_of_one_run_are_kept(
    db_conn: psycopg.Connection[Any], capsys: pytest.CaptureFixture[str], removed: dict[str, Any]
) -> None:
    """The dry run names the reason, and `--apply` keeps both documents and records."""
    ws, docs = _two_records_of_one_run(db_conn, removed, BOTH)
    records = _ids(db_conn, "research_records", ws)

    assert cli.main(["dedupe-documents", "--workspace-id", str(ws)]) == 0
    out = capsys.readouterr().out
    assert "one run holds other facts, entities or another summary for each copy" in out
    assert "Dry run, nothing changed: 0 merged, 0 readdressed, 1 skipped." in out

    services.merge_duplicate_documents(db_conn, workspace_id=ws, apply=True)
    assert docs <= _ids(db_conn, "documents", ws)
    assert _ids(db_conn, "research_records", ws) == records


@pytest.mark.parametrize(
    "removed", [BOTH, {"summary": "", "facts": ["Two."]}, {"facts": None, "entities": ["Tax"]}]
)
def test_a_record_that_adds_nothing_is_merged(
    db_conn: psycopg.Connection[Any], removed: dict[str, Any]
) -> None:
    ws, docs = _two_records_of_one_run(db_conn, removed, BOTH)

    services.merge_duplicate_documents(db_conn, workspace_id=ws, apply=True)

    assert len(docs & _ids(db_conn, "documents", ws)) == 1
