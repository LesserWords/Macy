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
from engine.contracts import CITABLE_FETCH_STATUSES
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
        # Of two records of one run, the one with the idea stays, with its text and status.
        if target is not None and not record["has_idea"]:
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


def _citable(doc: dict[str, Any]) -> bool:
    return doc["fetch_status"] in CITABLE_FETCH_STATUSES


def _merge_page(
    conn: psycopg.Connection[Any],
    workspace_id: uuid.UUID,
    address: str,
    docs: list[dict[str, Any]],
    report: dict[str, Any],
) -> None:
    # The copy a lookup finds today survives; without one, the oldest copy with usable text.
    kept = next((d for d in docs if d["canonical_url"] == address), None) or next(
        (d for d in docs if _citable(d)), docs[0]
    )
    for doc in docs:
        if doc is kept:
            continue
        if _citable(doc) and not _citable(kept):
            reason: str | None = "only this copy has text that a draft can cite"
        else:
            reason = _move(conn, workspace_id, doc["id"], kept["id"])
        if reason is None:
            report["merged"].append(
                {
                    "workspace_id": workspace_id,
                    "removed": doc["id"],
                    "kept": kept["id"],
                    "address": address,
                    "removed_status": doc["fetch_status"],
                    "kept_status": kept["fetch_status"],
                }
            )
        else:
            report["skipped"].append(
                {"workspace_id": workspace_id, "document_id": doc["id"], "reason": reason}
            )
    if kept["canonical_url"] != address:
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


def run(
    conn: psycopg.Connection[Any], *, workspace_id: uuid.UUID | None, apply: bool
) -> dict[str, Any]:
    """One transaction for each workspace; without `apply` each one is rolled back."""
    report: dict[str, Any] = {"applied": apply, "merged": [], "readdressed": [], "skipped": []}
    workspaces = [w["workspace_id"] for w in db.list_workspaces(conn)]
    if workspace_id is not None:
        if workspace_id not in workspaces:
            msg = f"Workspace {workspace_id} not found"
            raise ValueError(msg)
        workspaces = [workspace_id]
    for ws_id in workspaces:
        with conn.transaction() as transaction:
            _clean_workspace(conn, ws_id, report)
            if not apply:
                raise psycopg.Rollback(transaction)
    return report
