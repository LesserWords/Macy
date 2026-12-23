"""One-time clean-up of documents that an older ingest stored under a non-canonical address.

A lookup uses the canonical address, so it does not find such a document and stores the page a
second time (#330). The clean-up keeps one document for each address and moves the research
records and citations of the others to it.
"""

from __future__ import annotations

import uuid
from typing import Any

import psycopg

from engine import db
from engine.research import canonicalize_url


def _canonical(address: str) -> str:
    try:
        return canonicalize_url(address)
    except ValueError:
        return address


def _move(
    conn: psycopg.Connection[Any], workspace_id: uuid.UUID, removed: uuid.UUID, kept: uuid.UUID
) -> str | None:
    """Move every reference from `removed` to `kept` and delete it, else say why not."""
    records = db.list_records_of_document(conn, workspace_id=workspace_id, document_id=removed)
    targets = {
        r["run_id"]: r
        for r in db.list_records_of_document(conn, workspace_id=workspace_id, document_id=kept)
    }
    if any(r["has_idea"] and targets.get(r["run_id"], {}).get("has_idea") for r in records):
        return "one run holds an idea for each copy"
    for record in records:
        target = targets.get(record["run_id"])
        if target is None:
            db.move_research_record(
                conn, workspace_id=workspace_id, record_id=record["id"], document_id=kept
            )
        else:
            db.merge_research_record(
                conn, workspace_id=workspace_id, record_id=record["id"], into_id=target["id"]
            )
    db.replace_document(conn, workspace_id=workspace_id, document_id=removed, into_id=kept)
    return None


def _clean_workspace(
    conn: psycopg.Connection[Any], workspace_id: uuid.UUID, report: dict[str, Any]
) -> None:
    pages: dict[str, list[dict[str, Any]]] = {}
    for doc in db.list_document_addresses(conn, workspace_id=workspace_id):
        pages.setdefault(_canonical(doc["canonical_url"]), []).append(doc)
    for address, docs in pages.items():
        if all(d["canonical_url"] == address for d in docs):
            continue
        # The copy a lookup finds today survives; without one, the oldest copy does.
        kept = next((d for d in docs if d["canonical_url"] == address), docs[0])
        for doc in docs:
            if doc is kept:
                continue
            entry = {"workspace_id": workspace_id, "removed": doc["id"], "kept": kept["id"]}
            reason = _move(conn, workspace_id, doc["id"], kept["id"])
            if reason is None:
                report["merged"].append(entry)
            else:
                report["skipped"].append(
                    {"workspace_id": workspace_id, "document_id": doc["id"], "reason": reason}
                )
        if kept["canonical_url"] != address:
            db.set_document_address(
                conn, workspace_id=workspace_id, document_id=kept["id"], canonical_url=address
            )
            report["readdressed"].append({"workspace_id": workspace_id, "document_id": kept["id"]})


def run(
    conn: psycopg.Connection[Any], *, workspace_id: uuid.UUID | None, apply: bool
) -> dict[str, Any]:
    """One transaction for each workspace; without `apply` each one is rolled back."""
    report: dict[str, Any] = {"applied": apply, "merged": [], "readdressed": [], "skipped": []}
    workspaces = [workspace_id] if workspace_id else db.list_workspace_ids(conn)
    for ws_id in workspaces:
        with conn.transaction() as transaction:
            _clean_workspace(conn, ws_id, report)
            if not apply:
                raise psycopg.Rollback(transaction)
    return report
