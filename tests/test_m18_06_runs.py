"""M18-06 S12 Red->Green tests: Run now options and Re-run stage (#141)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

import psycopg
import pytest
from starlette.testclient import TestClient

from engine import budget, db, pipeline, services
from engine.integrations.fakes import FakeExtractor, FakeFeedSource, FakeLLM, FakeNewsSearch
from tests import test_m16_01_admin_api as admin_api
from tests.test_m16_02_runs_crawl_gate1 import _campaign

team = admin_api.team


def _client(monkeypatch: pytest.MonkeyPatch) -> TestClient:
    from engine.api.app import create_api_app

    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    monkeypatch.setenv("APP_ENV", "test")
    return TestClient(create_api_app())


def _statuses(conn: psycopg.Connection[Any], ws_id: uuid.UUID) -> list[str]:
    return [str(r["status"]) for r in db.list_runs(conn, workspace_id=ws_id)]


def _failed_run(conn: psycopg.Connection[Any], ws_id: uuid.UUID, user_id: uuid.UUID) -> uuid.UUID:
    camp_id = _campaign(conn, ws_id, user_id)
    now = datetime.now(UTC)
    run_id = db.create_run(
        conn,
        workspace_id=ws_id,
        campaign_id=camp_id,
        trigger="manual",
        status="failed",
        window_start=now - timedelta(days=7),
        window_end=now,
        run_cap_usd=Decimal("5.00"),
        code_version="0.1.0",
        pack_version="general-v1",
        created_by=user_id,
    )
    conn.commit()
    return run_id


def _post(
    client: TestClient, email: str, path: str, body: dict[str, Any]
) -> tuple[int, dict[str, Any]]:
    resp = client.post(path, json=body, headers=admin_api._login(client, email))
    return resp.status_code, resp.json()


def test_run_with_options_applied_by_worker(
    db_conn: psycopg.Connection[Any], team: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    ws_id = team["workspace_id"]
    _campaign(db_conn, ws_id, team["admin"])
    body = {
        "workspace_id": str(ws_id),
        "candidate_themes_count": 12,
        "research_depth": "deep",
        "window_days": 14,
        "run_cap_usd": "999.00",
    }
    with _client(monkeypatch) as client:
        status, out = _post(client, team["editor_email"], "/api/v1/runs", body)
    assert status == 201, out
    run_id = uuid.UUID(out["run_id"])
    run = db.get_run(db_conn, workspace_id=ws_id, run_id=run_id)
    assert run is not None
    assert round((run["window_end"] - run["window_start"]).total_seconds() / 86400) == 14
    assert Decimal(str(run["run_cap_usd"])) == Decimal("5.00")
    snap = db_conn.execute(
        "SELECT payload, actor_user_id FROM events WHERE workspace_id = %s AND entity_id = %s "
        "AND type = 'run.config_snapshot'",
        (ws_id, run_id),
    ).fetchall()
    assert snap == [({"candidate_themes_count": 12, "research_depth": "deep"}, team["editor"])]

    pipeline.process_next_queued_run(
        db_conn,
        workspace_id=ws_id,
        feed_adapter=FakeFeedSource(),
        news_search_adapter=FakeNewsSearch(),
        extractor_adapter=FakeExtractor(),
        llm_adapter=FakeLLM(),
    )
    summary = db.get_latest_run_event_payload(
        db_conn, workspace_id=ws_id, run_id=run_id, event_type="run.discovery_summary"
    )
    assert summary is not None
    assert summary["target_themes_count"] == 12
    assert summary["research_depth"] == "deep"
    assert summary["effective_window_days"] >= 14


@pytest.mark.parametrize(
    "bad",
    [
        {"candidate_themes_count": 4},
        {"candidate_themes_count": 31},
        {"research_depth": "extreme"},
        {"window_days": 0},
        {"window_days": 31},
    ],
)
def test_run_options_bounded_at_service(
    db_conn: psycopg.Connection[Any],
    team: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
    bad: dict[str, Any],
) -> None:
    ws_id = team["workspace_id"]
    camp_id = _campaign(db_conn, ws_id, team["admin"])
    with _client(monkeypatch) as client:
        status, out = _post(
            client, team["editor_email"], "/api/v1/runs", {"workspace_id": str(ws_id), **bad}
        )
    assert status == 400, out
    assert out["code"] == "INVALID_REQUEST"
    assert _statuses(db_conn, ws_id) == []
    with pytest.raises(ValueError, match="must be|Invalid research_depth"):
        services.run_now(
            db_conn, workspace_id=ws_id, campaign_id=camp_id, user_id=team["editor"], **bad
        )
    assert _statuses(db_conn, ws_id) == []


def test_run_roles(
    db_conn: psycopg.Connection[Any], team: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    ws_id = team["workspace_id"]
    run_id = _failed_run(db_conn, ws_id, team["admin"])
    ws = str(ws_id)
    with _client(monkeypatch) as client:
        start = _post(
            client, team["viewer_email"], "/api/v1/runs", {"workspace_id": ws, "window_days": 3}
        )
        rerun = _post(
            client,
            team["viewer_email"],
            f"/api/v1/runs/{run_id}/rerun",
            {"workspace_id": ws, "stage": "score"},
        )
    assert start[0] == 403, start
    assert start[1]["code"] == "PERMISSION_DENIED"
    assert rerun[0] == 403, rerun
    assert rerun[1]["code"] == "PERMISSION_DENIED"
    assert _statuses(db_conn, ws_id) == ["failed"]


def _events(conn: psycopg.Connection[Any], run_id: uuid.UUID, kind: str) -> int:
    row = conn.execute(
        "SELECT count(*) FROM events WHERE entity_id = %s AND type = %s", (run_id, kind)
    ).fetchone()
    assert row is not None
    return int(row[0])


@pytest.mark.parametrize(("stage", "research_runs"), [("research", 1), ("score", 0)])
def test_rerun_stage_resumes_failed_run(
    db_conn: psycopg.Connection[Any],
    team: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
    stage: str,
    research_runs: int,
) -> None:
    ws_id = team["workspace_id"]
    run_id = _failed_run(db_conn, ws_id, team["admin"])
    path = f"/api/v1/runs/{run_id}/rerun"
    body = {"workspace_id": str(ws_id), "stage": stage}
    with _client(monkeypatch) as client:
        bad = _post(client, team["editor_email"], path, {**body, "stage": "publish"})
        ok = _post(client, team["editor_email"], path, body)
        again = _post(client, team["editor_email"], path, body)
    assert bad[0] == 400, bad
    assert ok[0] == 200, ok
    assert ok[1]["run"]["status"] == "completed"
    assert again[0] == 400, again  # a completed run is not re-run
    rows = db_conn.execute(
        "SELECT actor_user_id, payload->>'stage' FROM events WHERE workspace_id = %s "
        "AND entity_id = %s AND type = 'run.stage_rerun'",
        (ws_id, run_id),
    ).fetchall()
    assert rows == [(team["editor"], stage)]
    # Re-run scoring must not pay for research again.
    assert _events(db_conn, run_id, "run.discovery_summary") == research_runs


def test_rerun_stage_refuses_while_campaign_has_active_run(
    db_conn: psycopg.Connection[Any], team: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    ws_id = team["workspace_id"]
    run_id = _failed_run(db_conn, ws_id, team["admin"])
    old = db.get_run(db_conn, workspace_id=ws_id, run_id=run_id)
    assert old is not None
    db.create_run(
        db_conn,
        workspace_id=ws_id,
        campaign_id=old["campaign_id"],
        trigger="manual",
        window_start=old["window_start"],
        window_end=old["window_end"],
        run_cap_usd=Decimal("5.00"),
        code_version="0.1.0",
        pack_version="general-v1",
        created_by=team["admin"],
    )
    db_conn.commit()
    with _client(monkeypatch) as client:
        status, out = _post(
            client,
            team["editor_email"],
            f"/api/v1/runs/{run_id}/rerun",
            {"workspace_id": str(ws_id), "stage": "score"},
        )
    assert status == 409, out
    assert out["code"] == "RUN_ALREADY_ACTIVE"
    assert sorted(_statuses(db_conn, ws_id)) == ["failed", "queued"]
    assert _events(db_conn, run_id, "run.stage_rerun") == 0


def test_rerun_stage_claims_run_once(
    db_conn: psycopg.Connection[Any], team: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    """A second click (another tab) that read the run as failed loses the claim."""
    ws_id = team["workspace_id"]
    run_id = _failed_run(db_conn, ws_id, team["admin"])
    real_check = budget.check_run_budget

    def other_tab_claims_first(conn: psycopg.Connection[Any], **kwargs: Any) -> Any:
        conn.execute("UPDATE runs SET status = 'running' WHERE id = %s", (run_id,))
        return real_check(conn, **kwargs)

    monkeypatch.setattr(budget, "check_run_budget", other_tab_claims_first)
    with _client(monkeypatch) as client:
        status, out = _post(
            client,
            team["editor_email"],
            f"/api/v1/runs/{run_id}/rerun",
            {"workspace_id": str(ws_id), "stage": "research"},
        )
    assert status == 409, out
    assert _events(db_conn, run_id, "run.stage_rerun") == 0
    assert _events(db_conn, run_id, "run.discovery_summary") == 0


def test_rerun_stage_needs_editorial_pipeline(
    db_conn: psycopg.Connection[Any], team: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    ws_id = team["workspace_id"]
    run_id = _failed_run(db_conn, ws_id, team["admin"])
    services.set_enabled_capabilities(
        db_conn,
        workspace_id=ws_id,
        user_id=team["admin"],
        enabled_capabilities=["core-compliance", "team-collab"],
    )
    db_conn.commit()
    with _client(monkeypatch) as client:
        status, out = _post(
            client,
            team["admin_email"],
            f"/api/v1/runs/{run_id}/rerun",
            {"workspace_id": str(ws_id), "stage": "score"},
        )
    assert status == 403, out
    assert out["code"] == "CAPABILITY_DISABLED"
    assert _statuses(db_conn, ws_id) == ["failed"]


def test_rerun_stage_refuses_other_workspace(
    db_conn: psycopg.Connection[Any], team: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    slug = f"ws-s12-other-{uuid.uuid4().hex[:8]}"
    other = services.create_workspace(db_conn, slug=slug, name="Other")["workspace_id"]
    email = f"other-{uuid.uuid4().hex[:6]}@example.com"
    owner = services.add_workspace_owner(db_conn, workspace_slug=slug, email=email)["user"][
        "user_id"
    ]
    services.set_enabled_capabilities(
        db_conn, workspace_id=other, user_id=owner, enabled_capabilities=admin_api.TEAM_CAPS
    )
    foreign_run = _failed_run(db_conn, other, owner)
    with _client(monkeypatch) as client:
        status, out = _post(
            client,
            team["admin_email"],
            f"/api/v1/runs/{foreign_run}/rerun",
            {"workspace_id": str(team["workspace_id"]), "stage": "score"},
        )
    assert status == 400, out
    with pytest.raises(ValueError, match="not found"):
        services.rerun_stage(
            db_conn,
            workspace_id=team["workspace_id"],
            run_id=foreign_run,
            user_id=team["admin"],
            stage="score",
        )
    assert _statuses(db_conn, other) == ["failed"]


@pytest.mark.parametrize(("cost", "run_scoped"), [("50.00", False), ("5.50", True)])
def test_rerun_stage_respects_caps(
    db_conn: psycopg.Connection[Any],
    team: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
    cost: str,
    run_scoped: bool,  # noqa: FBT001
) -> None:
    ws_id = team["workspace_id"]
    run_id = _failed_run(db_conn, ws_id, team["admin"])
    db.record_usage(
        db_conn,
        workspace_id=ws_id,
        run_id=run_id if run_scoped else None,
        stage="research",
        kind="llm",
        vendor="openrouter",
        cost_usd=Decimal(cost),
    )
    db_conn.commit()
    with _client(monkeypatch) as client:
        status, out = _post(
            client,
            team["editor_email"],
            f"/api/v1/runs/{run_id}/rerun",
            {"workspace_id": str(ws_id), "stage": "score"},
        )
    assert status == 402, out
    assert out["code"] == "BUDGET_CAP_EXCEEDED"
    assert _statuses(db_conn, ws_id) == ["blocked" if run_scoped else "failed"]
