"""Studio draft list API: latest revision per idea, publication mode (#306, #308)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

import psycopg
import pytest
from psycopg.rows import tuple_row
from starlette.testclient import TestClient

from engine import db, passwords, services
from tests.test_draft_review import seed_review_workspace

PASSWORD = "StudioPass!2026"  # noqa: S105


def _bed(conn: psycopg.Connection[Any], tag: str) -> dict[str, Any]:
    base = seed_review_workspace(conn, tag, include_other_owner=False)
    db.set_user_password_hash(
        conn, user_id=base["creator_id"], password_hash=passwords.hash_password(PASSWORD)
    )
    services.set_enabled_capabilities(
        conn,
        workspace_id=base["workspace_id"],
        user_id=base["creator_id"],
        enabled_capabilities=["core-compliance", "editorial-pipeline"],
    )
    conn.commit()
    return base


def _add_idea(
    conn: psycopg.Connection[Any],
    base: dict[str, Any],
    label: str,
    statuses: tuple[str, ...] = ("pass",),
) -> list[dict[str, Any]]:
    """Add one idea with a brief and one draft revision for each status, oldest first."""
    ws_id = base["workspace_id"]
    now = datetime.now(UTC)
    url = f"https://{label}.example.com/{uuid.uuid4().hex[:8]}"
    doc = db.upsert_document(
        conn,
        workspace_id=ws_id,
        source_id=base["source"]["id"],
        url=url,
        canonical_url=url,
        title=f"Doc {label}",
        published_at=now,
        date_status="verified",
        fetch_status="ok",
        extracted_text="Texto de apoio.",
        meta={"source_role": "data", "source_name": "Fonte", "facts": []},
    )
    rec = db.upsert_research_record(
        conn,
        workspace_id=ws_id,
        run_id=base["run_id"],
        document_id=doc["id"],
        status="verified",
        schema_version=1,
        payload={"headline": f"Idea {label}", "summary": "Resumo."},
    )
    opp = db.upsert_opportunity(
        conn,
        workspace_id=ws_id,
        run_id=base["run_id"],
        record_id=rec["id"],
        scores={"novelty": {"score": 8.0, "evidence": "x"}},
        total=Decimal("80.00"),
        rank=1,
        funnel_stage="mofu",
        confidence="high",
        angle=f"Angle {label}",
        status="approved",
        decided_by=base["creator_id"],
        decided_at=now,
    )
    brief = db.create_next_brief_version(
        conn,
        workspace_id=ws_id,
        opportunity_id=opp["id"],
        brand_profile_id=base["brand"]["id"],
        prompt_version="brief.md:v1",
        keywords=[],
        schema_version=1,
        payload={
            "topic": f"Topic {label}",
            "target_audience": "Gestores",
            "angle": "Eficiência",
            "primary_keyword": "varejo",
            "outline": ["Cenário"],
            "cta_goal": "Guia",
            "format": "blog",
            "brand_version": int(base["brand"]["version"]),
            "required_facts": [],
        },
    )
    drafts: list[dict[str, Any]] = []
    for revision, status in enumerate(statuses):
        drafts.append(
            db.create_next_draft_revision(
                conn,
                workspace_id=ws_id,
                brief_id=brief["id"],
                prompt_version="write_blog.md:v1",
                schema_version=1,
                payload={
                    "schema_version": 1,
                    "title": f"Title {label} r{revision}",
                    "meta_description": "Descrição.",
                    "slug": f"slug-{label}-{revision}",
                    "body_md": f"# Title {label}\n\nTexto.",
                    "faq": [],
                    "cta": "Fale conosco.",
                    "claims": [],
                },
                claims=[],
                status=status,
                revision=revision,
            )
        )
    return drafts


def _publish(
    conn: psycopg.Connection[Any], base: dict[str, Any], draft: dict[str, Any], mode: str
) -> dict[str, Any]:
    return db.upsert_draft_publication(
        conn,
        workspace_id=base["workspace_id"],
        draft_id=draft["id"],
        destination="markdown_export",
        mode=mode,
        status="published",
        title="Published title",
        url=f"https://example.com/{uuid.uuid4().hex[:8]}",
        published_at=datetime.now(UTC),
        error="raw error text",
        response={"raw": "publisher response"},
    )


def _client(base: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> TestClient:
    from engine.api.app import create_api_app

    monkeypatch.setenv("APP_ENV", "development")
    client = TestClient(create_api_app())
    client.__enter__()
    login = client.post(
        "/api/v1/auth/login", json={"email": base["creator_email"], "password": PASSWORD}
    )
    assert login.status_code == 200
    return client


def _items(client: TestClient, ws_id: Any) -> list[dict[str, Any]]:
    res = client.get(f"/api/v1/drafts?workspace_id={ws_id}")
    assert res.status_code == 200
    return list(res.json()["items"])


def _get(base: dict[str, Any], monkeypatch: pytest.MonkeyPatch, path: str) -> Any:
    client = _client(base, monkeypatch)
    try:
        return client.get(f"{path}?workspace_id={base['workspace_id']}")
    finally:
        client.__exit__(None, None, None)


def test_draft_list_has_latest_revision_of_every_idea(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    base = _bed(db_conn, "list")
    latest: dict[str, dict[str, Any]] = {}
    for n in range(33):
        latest[f"plain-{n}"] = _add_idea(db_conn, base, f"plain-{n}")[-1]
    latest["revision"] = _add_idea(db_conn, base, "needs-work", ("revision",))[-1]
    latest["reject"] = _add_idea(db_conn, base, "rejected", ("reject",))[-1]
    first, second = _add_idea(db_conn, base, "twice", ("revision", "pass"))
    latest["twice"] = second
    db_conn.commit()

    client = _client(base, monkeypatch)
    try:
        items = _items(client, base["workspace_id"])
    finally:
        client.__exit__(None, None, None)

    ids = [str(i["id"]) for i in items]
    assert len(ids) > 30
    assert len(ids) == len(set(ids))
    assert set(ids) == {str(d["id"]) for d in latest.values()}
    assert str(first["id"]) not in ids
    by_id = {str(i["id"]): i for i in items}
    assert by_id[str(latest["revision"]["id"])]["status"] == "revision"
    assert by_id[str(latest["reject"]["id"])]["status"] == "reject"
    assert by_id[str(second["id"])]["status"] == "pass"


def test_draft_list_prefers_the_newer_brief_version_over_a_higher_revision(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    base = _bed(db_conn, "briefv")
    old = _add_idea(db_conn, base, "briefv", ("pass", "pass"))
    with db_conn.cursor(row_factory=tuple_row) as cur:
        cur.execute("SELECT opportunity_id FROM briefs WHERE id = %s", (old[0]["brief_id"],))
        row = cur.fetchone()
    assert row is not None
    brief_v2 = db.create_next_brief_version(
        db_conn,
        workspace_id=base["workspace_id"],
        opportunity_id=row[0],
        brand_profile_id=base["brand"]["id"],
        prompt_version="brief.md:v1",
        keywords=[],
        schema_version=1,
        payload={
            "topic": "Topic briefv v2",
            "target_audience": "Gestores",
            "angle": "Eficiência",
            "primary_keyword": "varejo",
            "outline": ["Cenário"],
            "cta_goal": "Guia",
            "format": "blog",
            "brand_version": int(base["brand"]["version"]),
            "required_facts": [],
        },
    )
    assert brief_v2["version"] == 2
    newest = db.create_next_draft_revision(
        db_conn,
        workspace_id=base["workspace_id"],
        brief_id=brief_v2["id"],
        prompt_version="write_blog.md:v1",
        schema_version=1,
        payload={
            "schema_version": 1,
            "title": "Title briefv v2",
            "meta_description": "Descrição.",
            "slug": "slug-briefv-v2",
            "body_md": "# Title\n\nTexto.",
            "faq": [],
            "cta": "Fale conosco.",
            "claims": [],
        },
        claims=[],
        status="revision",
        revision=0,
    )
    db_conn.commit()

    client = _client(base, monkeypatch)
    try:
        ids = [str(i["id"]) for i in _items(client, base["workspace_id"])]
    finally:
        client.__exit__(None, None, None)

    assert ids == [str(newest["id"])]


def test_draft_list_names_live_when_a_later_draft_mode_publication_exists(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    base = _bed(db_conn, "both")
    draft = _add_idea(db_conn, base, "both", ("published",))[-1]
    for destination, mode, when in (
        ("markdown_export", "live", datetime(2026, 12, 1, tzinfo=UTC)),
        ("wordpress", "draft", datetime(2026, 12, 2, tzinfo=UTC)),
    ):
        db.upsert_draft_publication(
            db_conn,
            workspace_id=base["workspace_id"],
            draft_id=draft["id"],
            destination=destination,
            mode=mode,
            status="published",
            title="Published title",
            url=f"https://example.com/{uuid.uuid4().hex[:8]}",
            published_at=when,
            error=None,
            response={},
        )
    db_conn.commit()

    client = _client(base, monkeypatch)
    try:
        by_id = {str(i["id"]): i for i in _items(client, base["workspace_id"])}
    finally:
        client.__exit__(None, None, None)

    assert by_id[str(draft["id"])].get("publication_mode") == "live"
    assert by_id[str(draft["id"])].get("publication_destination") == "markdown_export"


def test_home_gate2_count_matches_the_pass_drafts_in_the_list(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    base = _bed(db_conn, "gate2")
    _add_idea(db_conn, base, "superseded", ("pass", "pass"))
    _add_idea(db_conn, base, "single", ("pass",))
    db_conn.commit()

    client = _client(base, monkeypatch)
    try:
        items = _items(client, base["workspace_id"])
        home = client.get(f"/api/v1/home?workspace_id={base['workspace_id']}")
    finally:
        client.__exit__(None, None, None)

    assert home.status_code == 200
    listed = sum(1 for i in items if i["status"] == "pass")
    assert listed == 2
    assert home.json()["status"]["gate2_awaiting_count"] == listed


def test_draft_list_names_the_publication_mode(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    base = _bed(db_conn, "mode")
    none = _add_idea(db_conn, base, "none", ("pass",))[-1]
    sent = _add_idea(db_conn, base, "sent", ("published",))[-1]
    live = _add_idea(db_conn, base, "live", ("published",))[-1]
    _publish(db_conn, base, sent, "draft")
    _publish(db_conn, base, live, "live")
    db_conn.commit()

    client = _client(base, monkeypatch)
    try:
        by_id = {str(i["id"]): i for i in _items(client, base["workspace_id"])}
    finally:
        client.__exit__(None, None, None)

    assert by_id[str(none["id"])].get("publication_mode", "missing") is None
    assert by_id[str(sent["id"])].get("publication_mode") == "draft"
    assert by_id[str(sent["id"])].get("publication_destination") == "markdown_export"
    assert by_id[str(live["id"])].get("publication_mode") == "live"


def test_publications_route_returns_mode(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    base = _bed(db_conn, "pubs")
    sent = _add_idea(db_conn, base, "sent", ("published",))[-1]
    _publish(db_conn, base, sent, "draft")
    db_conn.commit()

    res = _get(base, monkeypatch, "/api/v1/publications")

    assert res.status_code == 200
    items = res.json()["items"]
    assert len(items) == 1
    assert items[0].get("mode") == "draft"
    assert "response" not in items[0]
    assert "error" not in items[0]


def test_draft_detail_names_every_publication_mode(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    base = _bed(db_conn, "detail")
    sent = _add_idea(db_conn, base, "sent", ("published",))[-1]
    _publish(db_conn, base, sent, "draft")
    db_conn.commit()

    res = _get(base, monkeypatch, f"/api/v1/drafts/{sent['id']}")

    assert res.status_code == 200
    rows = res.json().get("publications", [])
    assert [(r["mode"], r["status"], r["destination"]) for r in rows] == [
        ("draft", "published", "markdown_export")
    ]
    keys = {"id", "destination", "mode", "status", "url", "title", "published_at"}
    assert set(rows[0]) == keys
    assert set(res.json()["publication"]) == keys


def test_a_failed_retry_keeps_the_publication_that_succeeded(
    db_conn: psycopg.Connection[Any],
) -> None:
    base = _bed(db_conn, "retry")
    draft = _add_idea(db_conn, base, "sent", ("published",))[-1]
    first = _publish(db_conn, base, draft, "draft")
    db_conn.commit()

    db.upsert_draft_publication(
        db_conn,
        workspace_id=base["workspace_id"],
        draft_id=draft["id"],
        destination="markdown_export",
        mode="live",
        status="failed",
        title="Other title",
        error="HTTP 500",
        response={"error": "HTTP 500"},
    )
    row = db.get_publication_for_draft(
        db_conn,
        workspace_id=base["workspace_id"],
        draft_id=draft["id"],
        destination="markdown_export",
    )

    assert row is not None
    assert (row["mode"], row["status"], row["url"]) == ("draft", "published", first["url"])
    assert row["title"] == first["title"]
    assert row["response"] == first["response"]
    assert row["error"] == "HTTP 500"


def test_a_failed_retry_answers_failed_while_the_success_stays(
    db_conn: psycopg.Connection[Any],
) -> None:
    base = _bed(db_conn, "answer")
    draft = _add_idea(db_conn, base, "sent", ("published",))[-1]
    _publish(db_conn, base, draft, "draft")
    db_conn.commit()
    meta = {
        "workspace_id": base["workspace_id"],
        "draft_id": draft["id"],
        "destination": "markdown_export",
        "mode": "live",
        "title": "Other title",
    }

    answer = services._record_failed_publication(db_conn, meta=meta, error_msg="HTTP 500")
    stored = db.get_publication_for_draft(
        db_conn,
        workspace_id=base["workspace_id"],
        draft_id=draft["id"],
        destination="markdown_export",
    )

    assert (answer["status"], answer["mode"]) == ("failed", "live")
    assert stored is not None
    assert (stored["status"], stored["mode"]) == ("published", "draft")


ITEM_FIELDS = {
    "id",
    "status",
    "created_at",
    "decided_at",
    "publication_mode",
    "publication_destination",
    "payload",
}


def _list(base: dict[str, Any], monkeypatch: pytest.MonkeyPatch, *queries: str) -> list[Any]:
    """Return the draft list answer of each extra query string, in order."""
    client = _client(base, monkeypatch)
    try:
        answers = [
            client.get(f"/api/v1/drafts?workspace_id={base['workspace_id']}{q}") for q in queries
        ]
    finally:
        client.__exit__(None, None, None)
    assert [a.status_code for a in answers] == [200] * len(queries)
    return [a.json() for a in answers]


def _announced(conn: psycopg.Connection[Any], base: dict[str, Any]) -> list[str]:
    rows = db.list_events(
        conn, workspace_id=base["workspace_id"], event_type="draft.awaiting_approval", limit=200
    )
    return sorted(str(r["entity_id"]) for r in rows)


def _same_time(conn: psycopg.Connection[Any], base: dict[str, Any]) -> None:
    conn.execute(
        "UPDATE drafts SET created_at = '2026-12-01T12:00:00Z' WHERE workspace_id = %s",
        (base["workspace_id"],),
    )


def test_draft_list_items_hold_only_list_fields(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    base = _bed(db_conn, "fields")
    _add_idea(db_conn, base, "a")
    other = _bed(db_conn, "fieldsother")
    _add_idea(db_conn, other, "b")
    db_conn.commit()

    client = _client(base, monkeypatch)
    try:
        own = client.get(f"/api/v1/drafts?workspace_id={base['workspace_id']}").json()
        foreign = client.get(f"/api/v1/drafts?workspace_id={other['workspace_id']}")
    finally:
        client.__exit__(None, None, None)

    assert [set(i) for i in own["items"]] == [ITEM_FIELDS]
    assert own["items"][0]["payload"] == {"title": "Title a r0"}
    assert foreign.status_code == 403


def test_draft_list_pages_fifty_and_breaks_ties_by_id(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    base = _bed(db_conn, "page")
    ids = [str(_add_idea(db_conn, base, f"p{n}")[-1]["id"]) for n in range(55)]
    _same_time(db_conn, base)
    db_conn.commit()

    first, more = _list(base, monkeypatch, "", "&limit=100")

    assert [i["id"] for i in first["items"]] == sorted(ids)[:50]
    assert [i["id"] for i in more["items"]] == sorted(ids)
    assert (first["total"], first["counts"], first["heads"]) == (55, {"pass": 55}, [])
    assert _announced(db_conn, base) == sorted(ids)


def test_draft_list_counts_and_heads_reach_every_status_below_the_page(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    base = _bed(db_conn, "heads")
    waiting = [str(_add_idea(db_conn, base, f"w{n}")[-1]["id"]) for n in range(3)]
    done = [_add_idea(db_conn, base, f"d{n}", ("published",))[-1] for n in range(7)]
    _publish(db_conn, base, done[0], "draft")
    _same_time(db_conn, base)
    db_conn.commit()

    (answer,) = _list(base, monkeypatch, "&limit=2")

    live_ids = sorted(str(d["id"]) for d in done[1:])
    assert [i["id"] for i in answer["items"]] == sorted(waiting)[:2]
    assert answer["total"] == 10
    assert answer["counts"] == {"pass": 3, "published": 6, "sent_draft": 1}
    assert sorted(i["id"] for i in answer["heads"]) == sorted(
        [sorted(waiting)[2], str(done[0]["id"]), *live_ids[:5]]
    )
    assert _announced(db_conn, base) == sorted(waiting)


def test_publications_route_counts_only_live_posts(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    base = _bed(db_conn, "live")
    sent, live, failed = (
        _add_idea(db_conn, base, label, ("published",))[-1] for label in ("s", "l", "f")
    )
    _publish(db_conn, base, sent, "draft")
    _publish(db_conn, base, live, "live")
    db.upsert_draft_publication(
        db_conn,
        workspace_id=base["workspace_id"],
        draft_id=failed["id"],
        destination="markdown_export",
        mode="live",
        status="failed",
        title="Failed title",
        error="HTTP 500",
        response={},
    )
    other = _bed(db_conn, "liveother")
    db_conn.commit()

    body = _get(base, monkeypatch, "/api/v1/publications").json()
    empty = _get(other, monkeypatch, "/api/v1/publications").json()

    assert (body["total"], len(body["items"]), body.get("live")) == (3, 3, 1)
    assert (empty["total"], empty["items"], empty.get("live")) == (0, [], 0)


def test_draft_queue_service_refuses_a_non_member(db_conn: psycopg.Connection[Any]) -> None:
    base = _bed(db_conn, "member")
    _add_idea(db_conn, base, "a")
    other = _bed(db_conn, "memberother")

    own = services.list_draft_queue(
        db_conn, workspace_id=base["workspace_id"], user_id=base["creator_id"]
    )
    with pytest.raises(PermissionError):
        services.list_draft_queue(
            db_conn, workspace_id=base["workspace_id"], user_id=other["creator_id"]
        )

    assert own["total"] == 1


def test_draft_list_order_is_action_then_waiting_then_newest(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    base = _bed(db_conn, "order")
    # label: status, created_at, decided_at
    rows = {
        "pass_old": ("pass", "2026-12-01", None),
        "pass_new": ("pass", "2026-12-03", None),
        "revision_old": ("revision", "2026-12-02", None),
        "revision_new": ("revision", "2026-12-05", None),
        "published_old": ("published", "2026-12-04", None),
        "published_new": ("published", "2026-12-06", None),
        "approved_old": ("approved", "2026-11-02", None),
        "approved_new": ("approved", "2026-11-01", "2026-12-07"),
    }
    ids: dict[str, str] = {}
    for label, (status, created, decided) in rows.items():
        ids[label] = str(_add_idea(db_conn, base, label.replace("_", "-"), (status,))[-1]["id"])
        db_conn.execute(
            "UPDATE drafts SET created_at = %s, decided_at = %s WHERE id = %s",
            (created, decided, ids[label]),
        )
    db_conn.commit()

    (answer,) = _list(base, monkeypatch, "&limit=3")

    assert [i["id"] for i in answer["items"]] == [
        ids["pass_new"],
        ids["pass_old"],
        ids["revision_new"],
    ]
    assert [i["id"] for i in answer["heads"]] == [
        ids["revision_old"],
        ids["approved_new"],
        ids["published_new"],
        ids["published_old"],
        ids["approved_old"],
    ]
    assert answer["items"][0]["payload"] == {"title": "Title pass-new r0"}
