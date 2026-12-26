"""One-time clean-ups of documents that an older ingest stored.

`run` merges the copies under a non-canonical address. `correct` repairs the marks (#348).

A lookup uses the canonical address, so it does not find such a document and stores the page a
second time (#330). The clean-up keeps one document for each address and moves the research
records and citations of the others to it.
"""

from __future__ import annotations

import uuid
from collections.abc import Callable
from datetime import timedelta
from typing import Any
from urllib.parse import urlsplit

import psycopg

from engine import db
from engine.contracts import NOT_FETCHED
from engine.research import canonicalize_url


def _canonical(address: str) -> str:
    try:
        return canonicalize_url(address)
    except ValueError:
        return address


# A higher number is worth more. A record or a document never gives way to a lower one.
_FETCH_RANK = {"ok": 2, NOT_FETCHED: 1}
_DATE_RANK = {"verified": 2, "inferred": 1}
_UNUSABLE_RECORDS = ("failed", "duplicate")
# The older ingest wrote its own clock as the date; the row time is the start of its transaction.
_INGEST_CLOCK = timedelta(minutes=5)


def _usable(record: dict[str, Any]) -> bool:
    return record["status"] not in _UNUSABLE_RECORDS


def _record_stays(record: dict[str, Any], other: dict[str, Any]) -> bool:
    """Of two records of one run: the one with the idea, else the usable one."""
    if record["has_idea"] or other["has_idea"]:
        return bool(record["has_idea"])
    return _usable(record) and not _usable(other)


def _holds_more(goes: dict[str, Any], stays: dict[str, Any]) -> bool:
    """Whether the payload that goes has a summary, fact or entity that the other lacks (#349)."""
    summary = goes.get("summary")
    return bool(summary and summary != stays.get("summary")) or any(
        item not in (stays.get(key) or [])
        for key in ("facts", "entities")
        for item in goes.get(key) or []
    )


def _record_conflict(pairs: list[tuple[dict[str, Any], dict[str, Any] | None]]) -> str | None:
    """Why the two records of one run cannot become one, else None."""
    for record, target in pairs:
        if target is None:
            continue
        stays, goes = (record, target) if _record_stays(record, target) else (target, record)
        if goes["has_idea"]:
            return "one run holds an idea for each copy"
        if _usable(goes) and not _usable(stays):
            return "one run has its idea on the record that cannot be read"
        if _usable(goes) and _holds_more(goes["payload"], stays["payload"]):
            return "one run holds other facts, entities or another summary for each copy"
    return None


def _move(
    conn: psycopg.Connection[Any], workspace_id: uuid.UUID, removed: uuid.UUID, kept: uuid.UUID
) -> str | None:
    """Move every reference from `removed` to `kept` and delete it, else say why not."""
    records = db.list_records_of_document(conn, workspace_id=workspace_id, document_id=removed)
    targets = {
        r["run_id"]: r
        for r in db.list_records_of_document(conn, workspace_id=workspace_id, document_id=kept)
    }
    pairs = [(r, targets.get(r["run_id"])) for r in records]
    if conflict := _record_conflict(pairs):
        return conflict
    for record, target in pairs:
        if target is not None and not _record_stays(record, target):
            db.merge_research_record(
                conn, workspace_id=workspace_id, record_id=record["id"], into_id=target["id"]
            )
            continue
        if target is not None:
            db.merge_research_record(
                conn, workspace_id=workspace_id, record_id=target["id"], into_id=record["id"]
            )
        db.move_research_record(
            conn, workspace_id=workspace_id, record_id=record["id"], document_id=kept
        )
    db.replace_document(conn, workspace_id=workspace_id, document_id=removed, into_id=kept)
    return None


def _text(doc: dict[str, Any]) -> str:
    return str(doc["extracted_text"] or "").strip()


def _old_ingest_wrote(doc: dict[str, Any]) -> bool:
    """Whether an ingest before #296 was the last writer: only an ingest leaves `meta` empty."""
    return (
        (doc["fetch_status"], doc["date_status"]) == ("ok", "verified")
        and doc["published_at"] is not None
        and not doc["meta"]
    )


def _fetched_before(doc: dict[str, Any]) -> bool:
    """A source or a hash is a trace of a fetch; before #295 an ingest kept both (#348)."""
    return bool(doc["source_id"] or doc["content_hash"])


def _as_ingested(doc: dict[str, Any]) -> dict[str, Any]:
    """The document with the status that an ingest stores today.

    Before #296 an ingest stored `ok`, `verified` and, without a date, its own clock.
    """
    published_at = doc["published_at"]
    invented = abs(published_at - doc["fetched_at"]) < _INGEST_CLOCK
    return {
        **doc,
        "fetch_status": NOT_FETCHED,
        "date_status": "unverified",
        "published_at": None if invented else published_at,
    }


def _honest(doc: dict[str, Any]) -> dict[str, Any]:
    """What a merge compares (#349). It deletes a copy, so a trace of a fetch counts as one."""
    return _as_ingested(doc) if _old_ingest_wrote(doc) and not _fetched_before(doc) else doc


def _worth(doc: dict[str, Any]) -> tuple[int, int, bool, int]:
    doc = _honest(doc)
    return (
        _FETCH_RANK.get(doc["fetch_status"], 0),
        _DATE_RANK.get(doc["date_status"], 0),
        doc["published_at"] is not None,
        len(_text(doc)),
    )


def _loss(removed: dict[str, Any], kept: dict[str, Any]) -> str | None:
    """What the workspace would lose with `removed`, else None. A doubt is a loss."""
    removed, kept = _honest(removed), _honest(kept)
    if _FETCH_RANK.get(removed["fetch_status"], 0) > _FETCH_RANK.get(kept["fetch_status"], 0):
        return "the removed copy has a better fetch status"
    if _DATE_RANK.get(removed["date_status"], 0) > _DATE_RANK.get(kept["date_status"], 0) or (
        removed["published_at"] not in (None, kept["published_at"])
    ):
        return "the removed copy has a better or another date"
    kept_meta = kept["meta"] or {}
    if _text(removed) not in _text(kept) or any(
        value and kept_meta.get(key) != value for key, value in (removed["meta"] or {}).items()
    ):
        return "the removed copy has text or details that the kept copy does not"
    return None


def _fragment(doc: dict[str, Any]) -> str:
    return str(urlsplit(doc["url"]).fragment or urlsplit(doc["canonical_url"]).fragment)


def _describe(doc: dict[str, Any]) -> dict[str, Any]:
    keys = ("id", "title", "fetch_status", "date_status")
    return {**{k: doc[k] for k in keys}, "characters": len(_text(doc))}


def _merge_page(
    conn: psycopg.Connection[Any],
    workspace_id: uuid.UUID,
    address: str,
    docs: list[dict[str, Any]],
    report: dict[str, Any],
) -> None:
    # The copy a lookup finds today survives; without one, the copy that is worth most.
    kept = next((d for d in docs if d["canonical_url"] == address), None) or max(docs, key=_worth)
    # The canonical form drops what follows '#', which some sites use to name a page.
    hashed = len({_fragment(d) for d in docs}) > 1
    for doc in docs:
        if doc is kept and not hashed:
            continue
        entry = {
            "workspace_id": workspace_id,
            "address": address,
            "removed": _describe(doc),
            "kept": _describe(kept),
        }
        if hashed:
            reason: str | None = "the addresses differ after '#', so they can be different pages"
        else:
            reason = _loss(doc, kept) or _move(conn, workspace_id, doc["id"], kept["id"])
        if reason is None:
            report["merged"].append(entry)
        else:
            report["skipped"].append({**entry, "document_id": doc["id"], "reason": reason})
    if not hashed and kept["canonical_url"] != address:
        db.set_document_address(
            conn, workspace_id=workspace_id, document_id=kept["id"], canonical_url=address
        )
        report["readdressed"].append({"workspace_id": workspace_id, "document_id": kept["id"]})


def _clean_workspace(
    conn: psycopg.Connection[Any], workspace_id: uuid.UUID, report: dict[str, Any]
) -> None:
    pages: dict[str, list[dict[str, Any]]] = {}
    for doc in db.list_document_addresses(conn, workspace_id=workspace_id):
        pages.setdefault(_canonical(doc["canonical_url"]), []).append(doc)
    for address, docs in pages.items():
        if any(d["canonical_url"] != address for d in docs):
            _merge_page(conn, workspace_id, address, docs, report)


def _correct_workspace(
    conn: psycopg.Connection[Any], workspace_id: uuid.UUID, report: dict[str, Any]
) -> None:
    for doc in db.list_document_addresses(conn, workspace_id=workspace_id):
        if not _old_ingest_wrote(doc):
            continue
        marks = _as_ingested(doc)
        db.set_document_marks(
            conn,
            workspace_id=workspace_id,
            document_id=doc["id"],
            fetch_status=marks["fetch_status"],
            date_status=marks["date_status"],
            published_at=marks["published_at"],
        )
        report["corrected"].append(
            {
                "workspace_id": workspace_id,
                "document_id": doc["id"],
                "url": doc["url"],
                "title": doc["title"],
                "published_at": doc["published_at"],
                "date_removed": marks["published_at"] is None,
                "fetched_before": _fetched_before(doc),
            }
        )


def _in_each_workspace(
    conn: psycopg.Connection[Any],
    clean: Callable[[psycopg.Connection[Any], uuid.UUID, dict[str, Any]], None],
    report: dict[str, Any],
    workspace_id: uuid.UUID | None,
) -> dict[str, Any]:
    """One transaction for each workspace; unless `applied`, each one is rolled back."""
    workspaces = [w["workspace_id"] for w in db.list_workspaces(conn)]
    if workspace_id is not None:
        if workspace_id not in workspaces:
            msg = f"Workspace {workspace_id} not found"
            raise ValueError(msg)
        workspaces = [workspace_id]
    for ws_id in workspaces:
        with conn.transaction() as transaction:
            clean(conn, ws_id, report)
            if not report["applied"]:
                raise psycopg.Rollback(transaction)
    return report


def run(
    conn: psycopg.Connection[Any], *, workspace_id: uuid.UUID | None, apply: bool
) -> dict[str, Any]:
    """Merge the copies of each page."""
    report: dict[str, Any] = {"applied": apply, "merged": [], "readdressed": [], "skipped": []}
    return _in_each_workspace(conn, _clean_workspace, report, workspace_id)


def correct(
    conn: psycopg.Connection[Any], *, workspace_id: uuid.UUID | None, apply: bool
) -> dict[str, Any]:
    """Store the status of today on each document that an old ingest wrote last (#348)."""
    report: dict[str, Any] = {"applied": apply, "corrected": []}
    return _in_each_workspace(conn, _correct_workspace, report, workspace_id)
