"""Red tests for #295, #297, #298 and #299: ingest, ad-hoc runs, audit events, key rotation."""

from __future__ import annotations

import asyncio
import uuid
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

import psycopg
import pytest
import yaml
from cryptography.fernet import Fernet

from engine import cli, db, safe_http, services
from engine.contracts import BrandProfile
from engine.integrations.config import plugin_config, set_workspace_integration
from engine.mcp.auth import IngestResearchRequest
from engine.mcp.mock_store import (
    DEMO_OWNER_ID,
    DEMO_WS_ID,
    LUMINA_OWNER_ID,
    LUMINA_WS_ID,
    MockStore,
)
from engine.mcp.server import create_mcp_server
from tests import test_m16_01_admin_api as admin_api
from tests.test_m18_06_import import PLAIN_MD, _count
from tests.test_m18_06_runs import _client, _failed_run, _post
from tests.test_topic_approval import _setup_approval_testbed

ROOT = Path(__file__).resolve().parent.parent
team = admin_api.team
PAGE = "https://example.org/optics-study"


def _save_brand(conn: psycopg.Connection[Any], ws: uuid.UUID, user: uuid.UUID) -> None:
    services.save_brand(
        conn,
        workspace_id=ws,
        user_id=user,
        profile=BrandProfile(
            brand_name="Shop Systems",
            target_persona="Store managers",
            canonical_domain="shop.example.com",
            voice="Plain and precise",
            positioning="Shop Systems runs the till and the fiscal notes.",
        ),
    )


def _seed(conn: psycopg.Connection[Any]) -> dict[str, Any]:
    """A workspace with a brand, a campaign and a weekly run that has one scored idea."""
    env = _setup_approval_testbed(conn, "i295", num_opps=1)
    _save_brand(conn, env["workspace_id"], env["creator_id"])
    conn.commit()
    return env


def _ingest(env: dict[str, Any], *urls: str, text: str = "Summary text.") -> dict[str, Any]:
    return services.ingest_external_research(
        workspace_id=env["workspace_id"],
        user_id=env["creator_id"],
        topic="Lens optics",
        documents=[{"title": f"Doc {u}", "url": u, "summary": text} for u in urls],
    )


def _gate1_ids(env: dict[str, Any]) -> list[uuid.UUID]:
    topics = services.list_topics_for_approval(
        workspace_id=env["workspace_id"], user_id=env["creator_id"]
    )
    return [t["id"] for t in topics]


def _scored_adhoc_idea(conn: psycopg.Connection[Any], env: dict[str, Any]) -> uuid.UUID:
    res = _ingest(env, "https://example.org/adhoc-source")
    opp = db.upsert_opportunity(
        conn,
        workspace_id=env["workspace_id"],
        run_id=res["run_id"],
        record_id=res["record_ids"][0],
        scores={"novelty": {"score": 7.0, "evidence": "ok"}},
        total=Decimal("70.00"),
        funnel_stage="tofu",
        confidence="high",
        angle="Ad-hoc angle",
        status="scored",
    )
    db.update_opportunity_rank(
        conn, workspace_id=env["workspace_id"], opportunity_id=opp["id"], rank=1
    )
    conn.commit()
    return uuid.UUID(str(opp["id"]))


def test_gate1_prefers_the_weekly_run(db_conn: psycopg.Connection[Any]) -> None:
    env = _seed(db_conn)
    _scored_adhoc_idea(db_conn, env)
    assert _gate1_ids(env) == env["opportunity_ids"]


def test_gate1_falls_back_to_the_adhoc_run(db_conn: psycopg.Connection[Any]) -> None:
    env = _seed(db_conn)
    services.decide_topic(
        db_conn,
        workspace_id=env["workspace_id"],
        opportunity_id=env["opportunity_ids"][0],
        decision="approved",
        user_id=env["creator_id"],
    )
    db_conn.commit()
    adhoc_idea = _scored_adhoc_idea(db_conn, env)
    assert _gate1_ids(env) == [adhoc_idea]


def test_rejected_import_does_not_reopen_its_idea(db_conn: psycopg.Connection[Any]) -> None:
    env = _seed(db_conn)
    ws = env["workspace_id"]
    doc = db.upsert_document(
        db_conn,
        workspace_id=ws,
        url="https://example.org/stale-study",
        canonical_url="https://example.org/stale-study",
        title="Stale study",
        date_status="unverified",
        fetch_status="ok",
        published_at=datetime.now(UTC),
    )
    db_conn.commit()
    front = {
        "title": "Fechamento de caixa sem retrabalho",
        "claims": [
            {"text": "O caixa fecha mais rapido.", "kind": "fact", "source_id": str(doc["id"])}
        ],
    }
    markdown = f"---\n{yaml.safe_dump(front, allow_unicode=True)}---\n\n{PLAIN_MD}"
    out = services.import_external_draft(
        workspace_id=ws, user_id=env["creator_id"], markdown_text=markdown
    )
    assert out["status"] == "reject"
    assert _gate1_ids(env) == env["opportunity_ids"]
    imported = db.list_opportunities(db_conn, workspace_id=ws, run_id=out["run_id"])
    assert [o["status"] for o in imported] != []
    assert all(o["status"] != "scored" for o in imported)


def test_rotate_key_names_skipped_rows(
    db_conn: psycopg.Connection[Any], capsys: pytest.CaptureFixture[str]
) -> None:
    ws_id = db.create_workspace(
        db_conn, slug=f"ws-rot-{uuid.uuid4().hex[:8]}", name="Rotation", industry_pack="general"
    )
    user_id = db.create_or_get_user(db_conn, email=f"rot-{uuid.uuid4().hex[:6]}@example.com")[
        "user_id"
    ]
    key1, key2, unknown = (Fernet.generate_key().decode() for _ in range(3))
    for port, key, name, secret in (
        ("feed_source", key1, "auth_token", "feed-token-123"),
        ("extractor", unknown, "api_key", "extr-secret-456"),
    ):
        set_workspace_integration(
            db_conn,
            workspace_id=ws_id,
            port=port,
            plugin="fake",
            secrets={name: secret},
            updated_by=user_id,
            encryption_key=key,
        )
    code = cli.main(
        [
            "rotate-key",
            f"--current-keys={key1}",
            f"--new-key={key2}",
            "--workspace-id",
            str(ws_id),
        ]
    )
    captured = capsys.readouterr()
    text = captured.out + captured.err
    assert code == 1
    assert "Rotated 1 integration secret(s)" in captured.out
    assert f"Skipped: workspace {ws_id}, port extractor" in captured.err
    assert "Skipped 1 integration secret(s)" in captured.err
    for hidden in (key1, key2, unknown, "feed-token-123", "extr-secret-456"):
        assert hidden not in text
    plugin_config(db_conn, workspace_id=ws_id, port="feed_source", encryption_key=key2)


def test_ingest_keeps_the_document_a_run_stored(db_conn: psycopg.Connection[Any]) -> None:
    env = _seed(db_conn)
    ws = env["workspace_id"]
    stored = db.upsert_document(
        db_conn,
        workspace_id=ws,
        url=PAGE,
        canonical_url=PAGE,
        title="Stored title",
        date_status="unverified",
        fetch_status="paywalled",
        extracted_text="Stored text.",
        meta={"facts": ["Stored fact."]},
    )
    db_conn.commit()
    res = _ingest(env, PAGE, text="Other text.")
    after = db.get_document_by_canonical_url(db_conn, workspace_id=ws, canonical_url=PAGE)
    assert after is not None
    for field in ("title", "extracted_text", "date_status", "fetch_status", "meta"):
        assert after[field] == stored[field], field
    assert res.get("reused_document_ids") == [stored["id"]]


def test_ingest_canonical_address_gives_one_document(db_conn: psycopg.Connection[Any]) -> None:
    env = _seed(db_conn)
    first = _ingest(env, PAGE)
    second = _ingest(env, f"{PAGE}?utm_source=newsletter")
    seeded = len(env["document_ids"])
    assert _count(db_conn, "documents", env["workspace_id"]) == seeded + 1
    assert second["document_ids"] == first["document_ids"]
    assert second.get("reused_document_ids") == first["document_ids"]


def test_ingest_leaves_one_event(db_conn: psycopg.Connection[Any]) -> None:
    env = _seed(db_conn)
    res = _ingest(env, PAGE, "https://example.org/second-study")
    events = db.list_events(
        db_conn, workspace_id=env["workspace_id"], event_type="research.ingested"
    )
    assert len(events) == 1
    assert events[0]["actor_user_id"] == env["creator_id"]
    assert events[0]["payload"] == {
        "run_id": str(res["run_id"]),
        "document_count": 2,
        "reused_document_count": 0,
    }


def test_ingest_is_atomic(db_conn: psycopg.Connection[Any]) -> None:
    env = _seed(db_conn)
    ws = env["workspace_id"]
    before = (_count(db_conn, "runs", ws), _count(db_conn, "documents", ws))
    with pytest.raises(safe_http.UnsafeURLError):
        _ingest(env, PAGE, "http://127.0.0.1/admin")
    db_conn.commit()
    assert (_count(db_conn, "runs", ws), _count(db_conn, "documents", ws)) == before
    assert db.list_events(db_conn, workspace_id=ws, event_type="research.ingested") == []


def test_role_texts_match_the_rule() -> None:
    bundle = create_mcp_server(mock=True, transport="stdio")
    tools = {t.name: (t.description or "") for t in asyncio.run(bundle.mcp.list_tools())}
    for name in (
        "macy_list_drafts_awaiting_approval",
        "macy_decide_draft",
        "macy_publish_draft",
        "macy_decide_topic",
        "macy_list_topics_awaiting_approval",
    ):
        text = tools[name].lower()
        assert "team-collab" in text, name
        assert "owner" not in text, name
        assert "creator only" not in text, name
    for locale, stale in (("en-US", "campaign owner"), ("pt-BR", "dono da campanha")):
        strings = (ROOT / "web" / "src" / "locales" / f"{locale}.json").read_text(encoding="utf-8")
        assert stale not in strings, locale


@pytest.mark.parametrize("action", ["import", "ingest"])
def test_rerun_is_allowed_after_adhoc_run(
    db_conn: psycopg.Connection[Any],
    team: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
    action: str,
) -> None:
    ws, admin = team["workspace_id"], team["admin"]
    run_id = _failed_run(db_conn, ws, admin)
    if action == "import":
        _save_brand(db_conn, ws, admin)
        db_conn.commit()
        services.import_external_draft(workspace_id=ws, user_id=admin, markdown_text=PLAIN_MD)
    else:
        services.ingest_external_research(
            workspace_id=ws,
            user_id=admin,
            topic="Lens optics",
            documents=[{"title": "Study", "url": PAGE, "summary": "Summary."}],
        )
    with _client(monkeypatch) as client:
        status, out = _post(
            client,
            team["editor_email"],
            f"/api/v1/runs/{run_id}/rerun",
            {"workspace_id": str(ws), "stage": "score"},
        )
    assert status == 200, out


def test_import_leaves_draft_created_event(db_conn: psycopg.Connection[Any]) -> None:
    env = _seed(db_conn)
    ws = env["workspace_id"]
    out = services.import_external_draft(
        workspace_id=ws, user_id=env["creator_id"], markdown_text=PLAIN_MD
    )
    events = db.list_events(
        db_conn, workspace_id=ws, event_type="draft.created", entity_id=out["draft_id"]
    )
    assert len(events) == 1
    assert events[0]["actor_user_id"] == env["creator_id"]
    payload = events[0]["payload"]
    assert payload["draft_id"] == str(out["draft_id"])
    assert payload["brief_id"] == str(out["brief_id"])
    assert payload["run_id"] == str(out["run_id"])
    assert payload["revision"] == 0
    assert payload["title"] == out["title"]


def test_status_and_report_use_the_weekly_run(db_conn: psycopg.Connection[Any]) -> None:
    env = _seed(db_conn)
    ws, user = env["workspace_id"], env["creator_id"]
    _ingest(env, PAGE)
    status = services.get_workspace_status(workspace_id=ws, user_id=user)
    report = services.get_weekly_report_resource(workspace_id=ws, user_id=user)
    shown = [str(r) for r in (status["latest_run"]["id"], report["run_id"])]
    assert shown == [str(env["run_id"])] * 2


def _end_weekly_run(conn: psycopg.Connection[Any], env: dict[str, Any], status: str) -> None:
    ws, run_id = env["workspace_id"], env["run_id"]
    for old, new in (("queued", "running"), ("running", status)):
        assert db.update_run_status(
            conn,
            workspace_id=ws,
            run_id=run_id,
            expected_status=old,
            new_status=new,
            blocked_reason="integration_missing" if new == "blocked" else None,
        )
    conn.commit()


def _weekly_status(conn: psycopg.Connection[Any], env: dict[str, Any]) -> str:
    row = db.get_run(conn, workspace_id=env["workspace_id"], run_id=env["run_id"])
    assert row is not None
    return str(row["status"])


@pytest.mark.parametrize("weekly", ["queued", "running"])
def test_scoring_prefers_an_active_run(db_conn: psycopg.Connection[Any], weekly: str) -> None:
    env = _seed(db_conn)
    ws, user = env["workspace_id"], env["creator_id"]
    if weekly == "running":
        assert db.update_run_status(
            db_conn,
            workspace_id=ws,
            run_id=env["run_id"],
            expected_status="queued",
            new_status="running",
        )
        db_conn.commit()
    _ingest(env, PAGE)
    scored = services.score_mcp_topics(workspace_id=ws, user_id=user, offline=True)
    assert str(scored["run_id"]) == str(env["run_id"])


@pytest.mark.parametrize("weekly", ["completed", "failed"])
def test_scoring_after_an_ingest_scores_the_ingest(
    db_conn: psycopg.Connection[Any], weekly: str
) -> None:
    env = _seed(db_conn)
    ws, user = env["workspace_id"], env["creator_id"]
    _end_weekly_run(db_conn, env, weekly)
    weekly_ideas = db.list_opportunities(db_conn, workspace_id=ws, run_id=env["run_id"])
    db_conn.commit()
    ingested = _ingest(env, PAGE)
    scored = services.score_mcp_topics(workspace_id=ws, user_id=user, offline=True)
    assert str(scored["run_id"]) == str(ingested["run_id"])
    assert scored["total_count"] == 1
    assert _weekly_status(db_conn, env) == weekly
    after = db.list_opportunities(db_conn, workspace_id=ws, run_id=env["run_id"])
    assert after == weekly_ideas


@pytest.mark.parametrize("stopped", ["failed", "blocked"])
def test_scoring_refuses_a_stopped_run_without_its_id(
    db_conn: psycopg.Connection[Any], stopped: str
) -> None:
    env = _seed(db_conn)
    _end_weekly_run(db_conn, env, stopped)
    with pytest.raises(ValueError, match="re-run it before you score"):
        services.score_mcp_topics(
            workspace_id=env["workspace_id"], user_id=env["creator_id"], offline=True
        )
    assert _weekly_status(db_conn, env) == stopped


def test_gate1_lists_an_adhoc_run_by_its_id(db_conn: psycopg.Connection[Any]) -> None:
    env = _seed(db_conn)
    idea = _scored_adhoc_idea(db_conn, env)
    row = db.get_opportunity(db_conn, workspace_id=env["workspace_id"], opportunity_id=idea)
    assert row is not None
    topics = services.list_topics_for_approval(
        workspace_id=env["workspace_id"], user_id=env["creator_id"], run_id=row["run_id"]
    )
    assert [t["id"] for t in topics] == [idea]


def test_ingest_keeps_the_record_a_run_extracted(db_conn: psycopg.Connection[Any]) -> None:
    env = _seed(db_conn)
    ws, run_id = env["workspace_id"], env["run_id"]
    before = db.list_research_records(db_conn, workspace_id=ws, run_id=run_id)[0]
    doc = db.get_document(db_conn, workspace_id=ws, document_id=before["document_id"])
    assert doc is not None
    res = services.ingest_external_research(
        workspace_id=ws,
        user_id=env["creator_id"],
        topic="Lens optics",
        documents=[{"title": "Other", "url": doc["canonical_url"], "summary": "Other."}],
        run_id=run_id,
    )
    after = db.list_research_records(db_conn, workspace_id=ws, run_id=run_id)
    assert after == [before]
    assert res["record_ids"] == [before["id"]]


def test_ingest_keeps_the_first_of_two_variants(db_conn: psycopg.Connection[Any]) -> None:
    env = _seed(db_conn)
    res = _ingest(env, PAGE, f"{PAGE}?utm_source=newsletter")
    records = db.list_research_records(
        db_conn, workspace_id=env["workspace_id"], run_id=res["run_id"]
    )
    assert [r["payload"]["headline"] for r in records] == [f"Doc {PAGE}"]


def _store_unusable(conn: psycopg.Connection[Any], ws: uuid.UUID, url: str = PAGE) -> uuid.UUID:
    doc = db.upsert_document(
        conn,
        workspace_id=ws,
        url=url,
        canonical_url=url,
        title="Stored title",
        date_status="unverified",
        fetch_status="http_error",
    )
    conn.commit()
    return uuid.UUID(str(doc["id"]))


def test_ingest_names_a_document_that_cannot_be_scored(db_conn: psycopg.Connection[Any]) -> None:
    env = _seed(db_conn)
    stored = _store_unusable(db_conn, env["workspace_id"])
    res = _ingest(env, "https://example.org/new-study", PAGE)
    assert res.get("reused_documents") == [
        {"document_id": stored, "fetch_status": "http_error", "date_status": "unverified"}
    ]
    assert res.get("entry_warnings") == [
        {
            "index": 1,
            "document_id": stored,
            "record_id": res["record_ids"][1],
            "reason": "not_scorable",
        }
    ]
    scored = services.score_mcp_topics(
        workspace_id=env["workspace_id"],
        user_id=env["creator_id"],
        run_id=res["run_id"],
        offline=True,
    )
    assert scored["total_count"] == 1


def test_ingest_names_a_record_it_kept(db_conn: psycopg.Connection[Any]) -> None:
    env = _seed(db_conn)
    ws, run_id, doc_id = env["workspace_id"], env["run_id"], env["document_ids"][0]
    db.upsert_research_record(
        db_conn,
        workspace_id=ws,
        run_id=run_id,
        document_id=doc_id,
        status="failed",
        schema_version=1,
        payload={},
    )
    doc = db.get_document(db_conn, workspace_id=ws, document_id=doc_id)
    assert doc is not None
    db_conn.commit()
    res = services.ingest_external_research(
        workspace_id=ws,
        user_id=env["creator_id"],
        topic="Lens optics",
        documents=[{"title": "Other", "url": doc["canonical_url"], "summary": "Other."}],
        run_id=run_id,
    )
    warnings = [(w["index"], w["reason"]) for w in res.get("entry_warnings", [])]
    assert warnings == [(0, "record_kept"), (0, "not_scorable")]


def test_ingest_names_an_entry_with_a_repeated_address(db_conn: psycopg.Connection[Any]) -> None:
    env = _seed(db_conn)
    res = _ingest(env, PAGE, f"{PAGE}?utm_source=newsletter")
    warnings = [(w["index"], w["reason"]) for w in res.get("entry_warnings", [])]
    assert warnings == [(1, "same_address")]
    assert res["reused_document_ids"] == []


def test_ingest_checks_every_address_before_it_writes(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    env = _seed(db_conn)
    ws = env["workspace_id"]
    before = (_count(db_conn, "runs", ws), _count(db_conn, "documents", ws))
    seen: list[tuple[int, int]] = []
    monkeypatch.setattr(
        safe_http,
        "validate_safe_url",
        lambda _url: seen.append((_count(db_conn, "runs", ws), _count(db_conn, "documents", ws))),
    )
    services.ingest_external_research(
        db_conn,
        workspace_id=ws,
        user_id=env["creator_id"],
        topic="Lens optics",
        documents=[{"title": u, "url": u} for u in (PAGE, "https://example.org/second")],
    )
    assert seen == [before, before]


def test_ingest_writes_in_address_order(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    """One write order for all ingests, so two of them cannot lock each other out."""
    env = _seed(db_conn)
    written: list[str] = []
    real = db.upsert_document

    def _spy(*args: Any, **kwargs: Any) -> dict[str, Any]:
        written.append(kwargs["canonical_url"])
        return real(*args, **kwargs)

    monkeypatch.setattr(db, "upsert_document", _spy)
    urls = ["https://example.org/c", "https://example.org/a", "https://example.org/b"]
    res = _ingest(env, *urls)
    assert written == sorted(urls)
    stored = [
        db.get_document(db_conn, workspace_id=env["workspace_id"], document_id=doc_id)
        for doc_id in res["document_ids"]
    ]
    assert [d["url"] for d in stored if d] == urls


@pytest.mark.parametrize("action", ["import", "adapt"])
def test_import_and_adapt_name_a_reused_document(
    db_conn: psycopg.Connection[Any], action: str
) -> None:
    env = _seed(db_conn)
    ws = env["workspace_id"]
    stored = _store_unusable(db_conn, ws)
    call = (
        services.import_external_draft if action == "import" else services.adapt_draft_for_workspace
    )
    out = call(
        workspace_id=ws,
        user_id=env["creator_id"],
        markdown_text=PLAIN_MD,
        sources=[
            {"title": "New", "url": "https://example.org/new-study", "summary": "New."},
            {"title": "Stored", "url": PAGE, "summary": "Stored."},
        ],
        offline=True,
    )
    assert out.get("reused_document_ids") == [stored]
    assert out.get("reused_documents") == [
        {"document_id": stored, "fetch_status": "http_error", "date_status": "unverified"}
    ]


def test_mock_store_scores_an_ingest() -> None:
    store = MockStore()
    who: dict[str, Any] = {"workspace_id": DEMO_WS_ID, "user_id": DEMO_OWNER_ID}
    runs = set(store._runs)
    with pytest.raises(safe_http.UnsafeURLError):
        store.ingest_research(
            IngestResearchRequest(
                **who, topic="Bad", documents=[{"title": "A"}, {"url": "http://127.0.0.1/x"}]
            )
        )
    assert set(store._runs) == runs
    res = store.ingest_research(
        IngestResearchRequest(
            **who, topic="Lens optics", documents=[{"title": "Study", "summary": "Summary."}]
        )
    )
    assert "summary" in store._documents_by_run[res["run_id"]][0]
    assert store.score_topics(**who)["run_id"] == res["run_id"]
    listed = store.list_topics_for_approval(**who, run_id=res["run_id"])
    assert [t["title"] for t in listed] == ["Study"]
    store._runs[res["run_id"]]["status"] = "failed"
    with pytest.raises(ValueError, match="re-run it before you score"):
        store.score_topics(**who)


def test_mock_store_without_a_run_asks_for_research() -> None:
    with pytest.raises(ValueError, match="run research first"):
        MockStore().score_topics(workspace_id=LUMINA_WS_ID, user_id=LUMINA_OWNER_ID)


@pytest.mark.parametrize("action", ["import", "ingest"])
def test_adhoc_run_uses_the_active_campaign(db_conn: psycopg.Connection[Any], action: str) -> None:
    env = _seed(db_conn)
    ws, user = env["workspace_id"], env["creator_id"]
    newer = db.create_campaign(
        db_conn,
        workspace_id=ws,
        name="Paused",
        locale="en-US",
        market="US",
        articles_per_week=1,
        schedule_cron="0 9 * * 1",
        monthly_cap_usd=Decimal("5.00"),
        run_cap_usd=Decimal("1.00"),
        config={},
        config_schema_version=1,
        created_by=user,
    )
    with db_conn.cursor() as cur:
        cur.execute("UPDATE campaigns SET status = 'paused' WHERE id = %s", (newer,))
    db_conn.commit()
    if action == "import":
        out = services.import_external_draft(workspace_id=ws, user_id=user, markdown_text=PLAIN_MD)
    else:
        out = _ingest(env, PAGE)
    run = db.get_run(db_conn, workspace_id=ws, run_id=out["run_id"])
    assert run is not None
    assert run["campaign_id"] == env["campaign_id"]
    assert run["run_cap_usd"] == Decimal("25.00")
