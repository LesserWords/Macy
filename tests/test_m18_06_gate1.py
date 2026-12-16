"""M18-06 S10 Red->Green tests: Gate 1 brief options, notes, and Reject the rest (#139)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

import psycopg
import pytest
from starlette.testclient import TestClient

from engine import db, passwords, services
from tests import test_m16_01_admin_api as admin_api
from tests.test_brief import _setup_approved_opportunity_env


def _client(monkeypatch: pytest.MonkeyPatch) -> TestClient:
    from engine.api.app import create_api_app

    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    monkeypatch.setenv("APP_ENV", "test")
    return TestClient(create_api_app())


def _env(conn: psycopg.Connection[Any], tag: str, *, with_brand: bool) -> dict[str, Any]:
    env = _setup_approved_opportunity_env(conn, tag, opp_status="scored", with_brand=with_brand)
    row = conn.execute("SELECT email FROM users WHERE id = %s", (env["user_id"],)).fetchone()
    env["email"] = row[0]  # type: ignore[index]
    db.set_user_password_hash(
        conn, user_id=env["user_id"], password_hash=passwords.hash_password(admin_api.PASSWORD)
    )
    conn.commit()
    return env


def _add_idea(conn: psycopg.Connection[Any], env: dict[str, Any], run_id: uuid.UUID) -> uuid.UUID:
    tag = uuid.uuid4().hex[:8]
    doc = db.upsert_document(
        conn,
        workspace_id=env["workspace_id"],
        source_id=env["primary_doc"]["source_id"],
        url=f"https://extra-{tag}.example.com/story",
        canonical_url=f"https://extra-{tag}.example.com/story",
        title=f"Extra story {tag}",
        published_at=datetime.now(UTC) - timedelta(days=1),
        date_status="verified",
        fetch_status="ok",
        extracted_text="Extra story text.",
    )
    rec = db.upsert_research_record(
        conn,
        workspace_id=env["workspace_id"],
        run_id=run_id,
        document_id=doc["id"],
        status="verified",
        schema_version=1,
        payload={"headline": f"Extra {tag}", "summary": "Extra.", "facts": [], "entities": []},
    )
    opp = db.upsert_opportunity(
        conn,
        workspace_id=env["workspace_id"],
        run_id=run_id,
        record_id=rec["id"],
        scores={"novelty": {"score": 6.0, "evidence": "Extra"}},
        total=Decimal("60.00"),
        rank=2,
        funnel_stage="tofu",
        confidence="medium",
        angle=f"Extra angle {tag}",
        status="scored",
    )
    conn.commit()
    return uuid.UUID(str(opp["id"]))


def _status(conn: psycopg.Connection[Any], env: dict[str, Any], opp_id: Any) -> str:
    opp = db.get_opportunity(conn, workspace_id=env["workspace_id"], opportunity_id=opp_id)
    assert opp is not None
    return str(opp["status"])


def test_approve_with_brief_options(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    env = _env(db_conn, "m1806g1opt", with_brand=True)
    opp_id = env["opportunity"]["id"]
    ws = str(env["workspace_id"])
    with _client(monkeypatch) as client:
        hdrs = admin_api._login(client, env["email"])
        resp = client.post(
            f"/api/v1/ideas/{opp_id}/decide",
            json={
                "workspace_id": ws,
                "decision": "approved",
                "note": "Lead with the pricing angle",
                "brief_options": {
                    "research_depth": "deep",
                    "format_slug": "blog-long",
                    "funnel_stage": "bofu",
                },
            },
            headers=hdrs,
        )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["status"] == "approved"
    assert body["decision_note"] == "Lead with the pricing angle"
    brief = db.get_latest_brief_for_opportunity(
        db_conn, workspace_id=env["workspace_id"], opportunity_id=opp_id
    )
    assert brief is not None
    assert body["brief_id"] == str(brief["id"])
    assert brief["payload"]["research_depth"] == "deep"
    assert brief["payload"]["format"] == "blog-long"
    assert brief["payload"]["funnel_stage"] == "bofu"


@pytest.mark.parametrize(
    "bad_options",
    [
        {"research_depth": "extreme"},
        {"format_slug": "../x"},
        {"format_slug": "blog-xl"},
        {"funnel_stage": "awareness"},
    ],
)
def test_approve_refuses_unknown_brief_options(
    db_conn: psycopg.Connection[Any],
    monkeypatch: pytest.MonkeyPatch,
    bad_options: dict[str, str],
) -> None:
    env = _env(db_conn, "m1806g1bad", with_brand=True)
    opp_id = env["opportunity"]["id"]
    with _client(monkeypatch) as client:
        resp = client.post(
            f"/api/v1/ideas/{opp_id}/decide",
            json={
                "workspace_id": str(env["workspace_id"]),
                "decision": "approved",
                "brief_options": bad_options,
            },
            headers=admin_api._login(client, env["email"]),
        )
    assert resp.status_code == 422, resp.text
    assert _status(db_conn, env, opp_id) == "scored"


def test_reject_rest_refuses_other_workspace(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    env_a = _env(db_conn, "m1806g1wsa", with_brand=False)
    env_b = _env(db_conn, "m1806g1wsb", with_brand=False)
    run_b = str(env_b["run_id"])
    with _client(monkeypatch) as client:
        hdrs = admin_api._login(client, env_a["email"])
        spoofed = client.post(
            "/api/v1/ideas/reject-rest",
            json={"workspace_id": str(env_a["workspace_id"]), "run_id": run_b},
            headers=hdrs,
        )
        foreign = client.post(
            "/api/v1/ideas/reject-rest",
            json={"workspace_id": str(env_b["workspace_id"]), "run_id": run_b},
            headers=hdrs,
        )
    assert spoofed.status_code == 400, spoofed.text
    assert spoofed.json()["code"] == "INVALID_REQUEST"
    assert foreign.status_code == 403, foreign.text
    assert foreign.json()["code"] == "PERMISSION_DENIED"
    assert _status(db_conn, env_b, env_b["opportunity"]["id"]) == "scored"


def test_reject_rest_scoped_to_run(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    env = _env(db_conn, "m1806g1rest", with_brand=False)
    run_a = env["run_id"]
    first = env["opportunity"]["id"]
    rest = [_add_idea(db_conn, env, run_a) for _ in range(2)]
    now = datetime.now(UTC)
    run_b = db.create_run(
        db_conn,
        workspace_id=env["workspace_id"],
        campaign_id=env["campaign_id"],
        trigger="manual",
        run_cap_usd=Decimal("25.00"),
        window_start=now - timedelta(days=14),
        window_end=now - timedelta(days=7),
        pack_version="general-v1",
        code_version="0.1.0",
        created_by=env["user_id"],
        status="completed",
    )
    other_run_idea = _add_idea(db_conn, env, run_b)
    ws = str(env["workspace_id"])

    with _client(monkeypatch) as client:
        hdrs = admin_api._login(client, env["email"])
        approved = client.post(
            f"/api/v1/ideas/{first}/decide",
            json={"workspace_id": ws, "decision": "approved"},
            headers=hdrs,
        )
        assert approved.status_code == 200, approved.text
        resp = client.post(
            "/api/v1/ideas/reject-rest",
            json={"workspace_id": ws, "run_id": str(run_a), "note": "Not this week"},
            headers=hdrs,
        )

    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["rejected_count"] == 2
    assert sorted(body["rejected_ids"]) == sorted(str(i) for i in rest)
    assert _status(db_conn, env, first) == "approved"
    assert [_status(db_conn, env, i) for i in rest] == ["rejected", "rejected"]
    assert _status(db_conn, env, other_run_idea) == "scored"
    rows = db_conn.execute(
        "SELECT entity_id, actor_user_id, payload FROM events "
        "WHERE workspace_id = %s AND type = 'topic.decided' AND payload->>'decision' = 'rejected'",
        (env["workspace_id"],),
    ).fetchall()
    assert sorted(str(r[0]) for r in rows) == sorted(str(i) for i in rest)
    assert all(str(r[1]) == str(env["user_id"]) for r in rows)
    assert all(r[2]["note"] == "Not this week" for r in rows)


def test_reject_rest_only_listed_ideas(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    env = _env(db_conn, "m1806g1ids", with_brand=False)
    listed = _add_idea(db_conn, env, env["run_id"])
    with _client(monkeypatch) as client:
        hdrs = admin_api._login(client, env["email"])
        resp = client.post(
            "/api/v1/ideas/reject-rest",
            json={
                "workspace_id": str(env["workspace_id"]),
                "run_id": str(env["run_id"]),
                "opportunity_ids": [str(listed)],
            },
            headers=hdrs,
        )
    assert resp.status_code == 200, resp.text
    assert resp.json()["rejected_count"] == 1
    assert _status(db_conn, env, listed) == "rejected"
    assert _status(db_conn, env, env["opportunity"]["id"]) == "scored"


@pytest.mark.parametrize(
    ("role", "team_collab", "expected"),
    [("viewer", True, 403), ("viewer", False, 403), ("editor", False, 403), ("editor", True, 200)],
)
def test_reject_rest_keeps_human_gate(  # noqa: PLR0913
    db_conn: psycopg.Connection[Any],
    monkeypatch: pytest.MonkeyPatch,
    role: str,
    team_collab: bool,  # noqa: FBT001
    expected: int,
) -> None:
    env = _env(db_conn, f"m1806g1{role}", with_brand=False)
    caps = {"workspace_id": env["workspace_id"], "user_id": env["user_id"]}
    services.set_enabled_capabilities(db_conn, **caps, enabled_capabilities=admin_api.TEAM_CAPS)
    email = f"{role}-{uuid.uuid4().hex[:6]}@example.com"
    member = db.create_or_get_user(db_conn, email=email)["user_id"]
    services.set_workspace_member_role(
        db_conn,
        workspace_id=env["workspace_id"],
        actor_user_id=env["user_id"],
        target_user_id=member,
        role=role,
    )
    if not team_collab:
        services.set_enabled_capabilities(
            db_conn, **caps, enabled_capabilities=["core-compliance", "editorial-pipeline"]
        )
    db.set_user_password_hash(
        db_conn, user_id=member, password_hash=passwords.hash_password(admin_api.PASSWORD)
    )
    db_conn.commit()
    with _client(monkeypatch) as client:
        hdrs = admin_api._login(client, email)
        resp = client.post(
            "/api/v1/ideas/reject-rest",
            json={"workspace_id": str(env["workspace_id"]), "run_id": str(env["run_id"])},
            headers=hdrs,
        )
    assert resp.status_code == expected, resp.text
    want = "rejected" if expected == 200 else "scored"
    assert _status(db_conn, env, env["opportunity"]["id"]) == want
    if expected == 403:
        assert resp.json()["code"] == "PERMISSION_DENIED"
