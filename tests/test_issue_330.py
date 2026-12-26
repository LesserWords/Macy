"""#330: the small review findings left from the import, ingest and format pack fixes."""

from __future__ import annotations

import uuid
from collections.abc import Callable
from typing import Any

import psycopg
import pytest

from engine import cli, db, safe_http, services
from engine.mcp.auth import IngestResearchRequest
from engine.mcp.mock_store import DEMO_OWNER_ID, DEMO_WS_ID, MockStore
from tests.test_m11_03_adapt_surfaces import _FISCAL_SOURCE, _adapt, _ids, _seed_vertical
from tests.test_m18_06_runs import _failed_run
from tests.test_writer import _seed_workspace_and_brief

OLD_ADDRESS = "https://example.org/fiscal-guide?utm_source=mail"


def test_blocked_adhoc_rerun_says_why(db_conn: psycopg.Connection[Any]) -> None:
    _, ws, owner = _seed_vertical(db_conn)
    _failed_run(db_conn, ws, owner)
    adhoc = services.ingest_external_research(
        db_conn, workspace_id=ws, user_id=owner, topic="Fiscal", documents=[_FISCAL_SOURCE]
    )["run_id"]
    db_conn.execute("UPDATE runs SET status = 'blocked' WHERE id = %s", (adhoc,))
    db_conn.commit()

    with pytest.raises(ValueError, match="made by an import or ingest"):
        services.rerun_stage(db_conn, workspace_id=ws, run_id=adhoc, user_id=owner, stage="score")


def test_adapt_checks_urls_before_spend(db_conn: psycopg.Connection[Any]) -> None:
    _, ws, owner = _seed_vertical(db_conn)
    runs = _ids(db_conn, "runs", ws)

    with pytest.raises(safe_http.UnsafeURLError):
        _adapt(db_conn, ws, owner, [{"title": "Local", "url": "http://127.0.0.1/x"}])

    assert _ids(db_conn, "runs", ws) == runs
    spent = db_conn.execute("SELECT 1 FROM usage_ledger WHERE workspace_id = %s", (ws,)).fetchone()
    assert spent is None


def test_mock_rescore_no_duplicate_ideas() -> None:
    store = MockStore()
    who: dict[str, Any] = {"workspace_id": DEMO_WS_ID, "user_id": DEMO_OWNER_ID}
    run_id = store.ingest_research(
        IngestResearchRequest(**who, topic="Optics", documents=[{"title": "Study"}])
    )["run_id"]

    store.score_topics(**who, run_id=run_id)
    store.score_topics(**who, run_id=run_id)

    listed = store.list_topics_for_approval(**who, run_id=run_id)
    assert [t["title"] for t in listed] == ["Study"]


def test_unknown_format_refusal_names_repair(db_conn: psycopg.Connection[Any]) -> None:
    seeded = _seed_workspace_and_brief(db_conn)
    ws, user = seeded["workspace_id"], seeded["user_id"]
    brief = seeded["brief_row"]
    draft = services.import_external_draft(
        db_conn, workspace_id=ws, user_id=user, brief_id=brief["id"], markdown_text="# T\n\nBody."
    )
    db_conn.execute("UPDATE drafts SET status = 'draft' WHERE id = %s", (draft["draft_id"],))
    db_conn.execute(
        "UPDATE briefs SET payload = jsonb_set(payload, '{format}', '\"blogg\"') WHERE id = %s",
        (brief["id"],),
    )
    db_conn.commit()

    refusals: tuple[Callable[[], object], ...] = (
        lambda: services.evaluate_draft(
            db_conn, workspace_id=ws, draft_id=draft["draft_id"], user_id=user, offline=True
        ),
        lambda: services.build_brief_ai_action(
            db_conn, workspace_id=ws, brief_id=brief["id"], user_id=user, kind="regenerate_brief"
        ),
        lambda: services.run_brief_ai_action(
            db_conn,
            workspace_id=ws,
            brief_id=brief["id"],
            user_id=user,
            kind="regenerate_brief",
            target="integrated",
            offline=True,
            confirm_unknown_cost=True,
        ),
        lambda: services.revise_brief(
            db_conn,
            workspace_id=ws,
            opportunity_id=brief["opportunity_id"],
            user_id=user,
            findings=["x"],
            offline=True,
        ),
    )
    for refuse in refusals:
        with pytest.raises(services.UnknownBriefFormatError, match="Unknown format_slug 'blogg'"):
            refuse()


def _old_and_new_document(
    db_conn: psycopg.Connection[Any],
) -> tuple[uuid.UUID, uuid.UUID, uuid.UUID, uuid.UUID]:
    """One page stored twice: a draft cites the old, non-canonical copy."""
    _, ws, owner = _seed_vertical(db_conn)
    draft_id = _adapt(db_conn, ws, owner, [_FISCAL_SOURCE])["draft_id"]
    (old,) = _ids(db_conn, "documents", ws)
    db_conn.execute("UPDATE documents SET canonical_url = %s WHERE id = %s", (OLD_ADDRESS, old))
    db_conn.commit()
    new = services.ingest_external_research(
        db_conn, workspace_id=ws, user_id=owner, topic="Fiscal", documents=[_FISCAL_SOURCE]
    )["document_ids"][0]
    return ws, old, new, draft_id


def _references(db_conn: psycopg.Connection[Any], ws: uuid.UUID, document_id: uuid.UUID) -> int:
    row = db_conn.execute(
        "SELECT (SELECT count(*) FROM research_records WHERE workspace_id = %(ws)s "
        "AND document_id = %(doc)s) + (SELECT count(*) FROM draft_claims "
        "WHERE workspace_id = %(ws)s AND document_id = %(doc)s) + (SELECT count(*) FROM drafts "
        "WHERE workspace_id = %(ws)s AND payload::text LIKE '%%' || %(doc)s::text || '%%')",
        {"ws": ws, "doc": document_id},
    ).fetchone()
    assert row is not None
    return int(row[0])


def test_merge_duplicate_documents(db_conn: psycopg.Connection[Any]) -> None:
    ws, old, new, draft_id = _old_and_new_document(db_conn)
    cited = _references(db_conn, ws, old)

    dry = services.merge_duplicate_documents(db_conn, workspace_id=ws)

    (entry,) = dry.get("merged", [])
    assert (entry["workspace_id"], entry["removed"]["id"], entry["kept"]["id"]) == (ws, old, new)
    assert dry.get("applied") is False
    assert _ids(db_conn, "documents", ws) == {old, new}
    assert _references(db_conn, ws, old) == cited

    applied = services.merge_duplicate_documents(db_conn, workspace_id=ws, apply=True)

    assert applied.get("merged") == dry.get("merged")
    assert _ids(db_conn, "documents", ws) == {new}
    assert _references(db_conn, ws, old) == 0
    claims = db.list_draft_claims(db_conn, workspace_id=ws, draft_id=draft_id)
    assert new in {c["document_id"] for c in claims}
    assert services.merge_duplicate_documents(db_conn, workspace_id=ws).get("merged") == []


def test_merge_readdresses_a_lone_document(db_conn: psycopg.Connection[Any]) -> None:
    ws, old, new, _ = _old_and_new_document(db_conn)
    services.merge_duplicate_documents(db_conn, workspace_id=ws, apply=True)
    assert old not in _ids(db_conn, "documents", ws)
    db_conn.execute("UPDATE documents SET canonical_url = %s WHERE id = %s", (OLD_ADDRESS, new))
    db_conn.commit()

    out = services.merge_duplicate_documents(db_conn, workspace_id=ws, apply=True)

    doc = db.get_document(db_conn, workspace_id=ws, document_id=new)
    assert doc is not None
    assert doc["canonical_url"] == "https://example.org/fiscal-guide"
    assert out.get("readdressed") == [{"workspace_id": ws, "document_id": new}]


@pytest.mark.parametrize("ideas", [1, 2])
def test_merge_two_copies_of_one_run(db_conn: psycopg.Connection[Any], ideas: int) -> None:
    """One run holds a record of each copy. One idea moves; two ideas cannot be joined."""
    ws, old, new, _ = _old_and_new_document(db_conn)
    record = db_conn.execute(
        "SELECT id, run_id FROM research_records WHERE workspace_id = %s AND document_id = %s "
        "AND id IN (SELECT record_id FROM opportunities)",
        (ws, old),
    ).fetchone()
    assert record is not None
    twin = db.upsert_research_record(
        db_conn,
        workspace_id=ws,
        run_id=record[1],
        document_id=new,
        status="extracted",
        schema_version=1,
        payload={},
    )["id"]
    if ideas == 2:
        db.upsert_opportunity(
            db_conn,
            workspace_id=ws,
            run_id=record[1],
            record_id=twin,
            scores={},
            total=1,
            angle="Twin",
            funnel_stage="mofu",
            confidence="low",
        )
    db_conn.commit()

    out = services.merge_duplicate_documents(db_conn, workspace_id=ws, apply=True)

    assert (old in _ids(db_conn, "documents", ws)) is (ideas == 2)
    assert [s["document_id"] for s in out.get("skipped", [])] == ([old] if ideas == 2 else [])


def test_cli_dedupe_documents_is_a_dry_run(
    db_conn: psycopg.Connection[Any], capsys: pytest.CaptureFixture[str]
) -> None:
    ws, old, new, _ = _old_and_new_document(db_conn)

    code = cli.main(["dedupe-documents", "--workspace-id", str(ws)])

    assert code == 0
    assert "Dry run" in capsys.readouterr().out
    assert _ids(db_conn, "documents", ws) == {old, new}


def test_merge_keeps_the_only_usable_copy(db_conn: psycopg.Connection[Any]) -> None:
    ws, old, new, _ = _old_and_new_document(db_conn)
    db_conn.execute("UPDATE documents SET fetch_status = 'paywalled' WHERE id = %s", (new,))
    db_conn.commit()

    out = services.merge_duplicate_documents(db_conn, workspace_id=ws, apply=True)

    assert _ids(db_conn, "documents", ws) == {old, new}
    assert [s["document_id"] for s in out["skipped"]] == [old]


def test_merge_keeps_the_record_of_the_idea(db_conn: psycopg.Connection[Any]) -> None:
    ws, old, new, _ = _old_and_new_document(db_conn)
    record = db_conn.execute(
        "SELECT id, run_id, payload FROM research_records WHERE workspace_id = %s "
        "AND document_id = %s AND id IN (SELECT record_id FROM opportunities)",
        (ws, old),
    ).fetchone()
    assert record is not None
    db.upsert_research_record(
        db_conn,
        workspace_id=ws,
        run_id=record[1],
        document_id=new,
        status="failed",
        schema_version=1,
        payload={"error": "no text"},
    )
    db_conn.commit()

    services.merge_duplicate_documents(db_conn, workspace_id=ws, apply=True)

    kept = db_conn.execute(
        "SELECT document_id, payload FROM research_records WHERE id = %s", (record[0],)
    ).fetchone()
    assert kept == (new, record[2])


def test_merge_refuses_an_unknown_workspace(db_conn: psycopg.Connection[Any]) -> None:
    with pytest.raises(ValueError, match="not found"):
        services.merge_duplicate_documents(db_conn, workspace_id=uuid.uuid4())


def test_merge_drops_a_record_without_an_idea(db_conn: psycopg.Connection[Any]) -> None:
    ws, old, new, _ = _old_and_new_document(db_conn)
    record = db_conn.execute(
        "SELECT run_id FROM research_records WHERE workspace_id = %s AND document_id = %s",
        (ws, new),
    ).fetchone()
    assert record is not None
    db.upsert_research_record(
        db_conn,
        workspace_id=ws,
        run_id=record[0],
        document_id=old,
        status="extracted",
        schema_version=1,
        payload={},
    )
    db_conn.commit()

    services.merge_duplicate_documents(db_conn, workspace_id=ws, apply=True)

    assert _ids(db_conn, "documents", ws) == {new}


def test_cli_dedupe_documents_names_each_change(
    db_conn: psycopg.Connection[Any], capsys: pytest.CaptureFixture[str]
) -> None:
    ws, old, new, _ = _old_and_new_document(db_conn)
    db_conn.execute("UPDATE documents SET fetch_status = 'paywalled' WHERE id = %s", (new,))
    for address in ("https://EXAMPLE.org/lone", "no address"):
        db.upsert_document(
            db_conn,
            workspace_id=ws,
            url=address,
            canonical_url=address,
            title="Lone",
            date_status="unverified",
            fetch_status="ok",
        )
    db_conn.commit()

    code = cli.main(["dedupe-documents", "--workspace-id", str(ws), "--apply"])

    out = capsys.readouterr().out
    assert code == 0
    assert f"document {old}: the removed copy has a better fetch status" in out
    assert "New address:" in out
    assert "Done: 0 merged, 1 readdressed, 1 skipped." in out


FULL = "Integrating till and tax work cuts retyping at closing time."


def _copy(
    db_conn: psycopg.Connection[Any], ws: uuid.UUID, address: str, **fields: Any
) -> uuid.UUID:
    row = db.upsert_document(
        db_conn,
        workspace_id=ws,
        url=address,
        canonical_url=address,
        **{
            "title": "Page",
            "date_status": "unverified",
            "fetch_status": "ok",
            "extracted_text": FULL,
            **fields,
        },
    )
    return uuid.UUID(str(row["id"]))


@pytest.mark.parametrize(
    ("old", "new", "reason"),
    [
        ({}, {"extracted_text": "https://example.org/page"}, "text"),
        ({}, {"extracted_text": None}, "text"),
        ({"meta": {"facts": ["One."]}}, {}, "text or details"),
        ({"published_at": "2026-11-02T00:00:00Z"}, {}, "date"),
        ({"date_status": "verified"}, {}, "date"),
        ({}, {"fetch_status": "not_fetched"}, "fetch status"),
    ],
)
def test_merge_skips_when_the_kept_copy_holds_less(
    db_conn: psycopg.Connection[Any], old: dict[str, Any], new: dict[str, Any], reason: str
) -> None:
    _, ws, _ = _seed_vertical(db_conn)
    removed = _copy(db_conn, ws, "https://example.org/page?utm_source=mail", **old)
    kept = _copy(db_conn, ws, "https://example.org/page", **new)
    db_conn.commit()

    out = services.merge_duplicate_documents(db_conn, workspace_id=ws, apply=True)

    assert _ids(db_conn, "documents", ws) == {removed, kept}
    (skipped,) = out["skipped"]
    assert skipped["document_id"] == removed
    assert reason in skipped["reason"]


def test_merge_takes_a_copy_that_holds_more(db_conn: psycopg.Connection[Any]) -> None:
    _, ws, _ = _seed_vertical(db_conn)
    _copy(db_conn, ws, "https://example.org/page?utm_source=mail", extracted_text="till and tax")
    kept = _copy(db_conn, ws, "https://example.org/page", date_status="verified")
    db_conn.commit()

    services.merge_duplicate_documents(db_conn, workspace_id=ws, apply=True)

    assert _ids(db_conn, "documents", ws) == {kept}


def test_merge_keeps_pages_that_differ_after_the_hash(db_conn: psycopg.Connection[Any]) -> None:
    _, ws, _ = _seed_vertical(db_conn)
    pages = {
        _copy(db_conn, ws, "https://app.example.org/#/prices"),
        _copy(db_conn, ws, "https://app.example.org/#/security"),
    }
    db_conn.commit()

    out = services.merge_duplicate_documents(db_conn, workspace_id=ws, apply=True)

    assert _ids(db_conn, "documents", ws) == pages
    assert (out["merged"], out["readdressed"]) == ([], [])
    assert {s["document_id"] for s in out["skipped"]} == pages
    assert all("after '#'" in s["reason"] for s in out["skipped"])


def test_cli_dedupe_documents_describes_both_copies(
    db_conn: psycopg.Connection[Any], capsys: pytest.CaptureFixture[str]
) -> None:
    _, ws, _ = _seed_vertical(db_conn)
    _copy(db_conn, ws, "https://example.org/page?utm_source=mail", title="Old title")
    _copy(db_conn, ws, "https://example.org/page", title="New title", extracted_text="Short.")
    db_conn.commit()

    cli.main(["dedupe-documents", "--workspace-id", str(ws)])

    out = capsys.readouterr().out
    assert f"'Old title', {len(FULL)} characters, ok, date unverified" in out
    assert "'New title', 6 characters, ok, date unverified" in out


@pytest.mark.parametrize("unusable", ["failed", "duplicate"])
def test_merge_prefers_the_usable_record(db_conn: psycopg.Connection[Any], unusable: str) -> None:
    """Neither record has an idea: the record that a brief can read stays."""
    ws, old, new, _ = _old_and_new_document(db_conn)
    run = db_conn.execute(
        "SELECT run_id, id FROM research_records WHERE workspace_id = %s AND document_id = %s",
        (ws, new),
    ).fetchone()
    assert run is not None
    other = db.upsert_research_record(
        db_conn,
        workspace_id=ws,
        run_id=run[0],
        document_id=old,
        status="extracted",
        schema_version=1,
        payload={"summary": "Readable."},
    )["id"]
    db_conn.execute(
        "UPDATE research_records SET status = %s, duplicate_of = %s WHERE id = %s",
        (unusable, other if unusable == "duplicate" else None, run[1]),
    )
    db_conn.commit()

    services.merge_duplicate_documents(db_conn, workspace_id=ws, apply=True)

    kept = db_conn.execute(
        "SELECT id, status FROM research_records WHERE workspace_id = %s AND run_id = %s",
        (ws, run[0]),
    ).fetchall()
    assert kept == [(other, "extracted")]


def test_merge_skips_an_idea_on_an_unreadable_record(db_conn: psycopg.Connection[Any]) -> None:
    ws, old, new, _ = _old_and_new_document(db_conn)
    record = db_conn.execute(
        "UPDATE research_records SET status = 'failed' WHERE workspace_id = %s "
        "AND document_id = %s AND id IN (SELECT record_id FROM opportunities) RETURNING run_id",
        (ws, old),
    ).fetchone()
    assert record is not None
    db.upsert_research_record(
        db_conn,
        workspace_id=ws,
        run_id=record[0],
        document_id=new,
        status="extracted",
        schema_version=1,
        payload={},
    )
    db_conn.commit()

    out = services.merge_duplicate_documents(db_conn, workspace_id=ws, apply=True)

    assert [s["reason"] for s in out["skipped"]] == [
        "one run has its idea on the record that cannot be read"
    ]
    assert _ids(db_conn, "documents", ws) == {old, new}
