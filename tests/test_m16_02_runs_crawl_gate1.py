"""M16-02 Red->Green tests: Studio Runs, site crawl mode, and Gate 1 brief parity (#28)."""

from __future__ import annotations

import uuid
from decimal import Decimal
from typing import Any
from urllib.parse import urlparse

import psycopg
import pytest

from engine import db, passwords, services
from engine.safe_http import SafeResponse
from tests import test_m16_01_admin_api as admin_api
from tests.test_brief import _setup_approved_opportunity_env

team = admin_api.team


def _campaign(conn: psycopg.Connection[Any], ws_id: uuid.UUID, user_id: uuid.UUID) -> uuid.UUID:
    camp_id = db.create_campaign(
        conn,
        workspace_id=ws_id,
        name="Runs campaign",
        locale="pt-BR",
        market="BR",
        articles_per_week=1,
        schedule_cron="0 9 * * 1",
        monthly_cap_usd=Decimal("50.00"),
        run_cap_usd=Decimal("5.00"),
        config={},
        config_schema_version=1,
        created_by=user_id,
    )
    conn.commit()
    return camp_id


def test_runs_start_history_and_viewer_refusal(
    team: dict[str, Any], db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    ws = str(team["workspace_id"])
    body = {"workspace_id": ws}
    with admin_api._client(monkeypatch) as client:
        hdrs = admin_api._login(client, team["editor_email"])
        assert client.post("/api/v1/runs", json=body, headers=hdrs).status_code == 400

        camp_id = _campaign(db_conn, team["workspace_id"], team["admin"])
        started = client.post("/api/v1/runs", json=body, headers=hdrs)
        assert started.status_code == 201, started.text
        run_id = started.json()["run_id"]
        again = client.post("/api/v1/runs", json=body, headers=hdrs)
        assert again.status_code == 409
        assert again.json()["code"] == "RUN_ALREADY_ACTIVE"

        hdrs = admin_api._login(client, team["viewer_email"])
        refused = client.post("/api/v1/runs", json=body, headers=hdrs)
        assert refused.status_code == 403
        items = client.get(f"/api/v1/runs?workspace_id={ws}").json()["items"]
        assert [(i["id"], i["campaign_id"], i["status"]) for i in items] == [
            (run_id, str(camp_id), "queued")
        ]


def test_site_crawl_mode_respects_free_plan_cap(
    team: dict[str, Any], db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    services.set_enabled_capabilities(
        db_conn,
        workspace_id=team["workspace_id"],
        user_id=team["admin"],
        enabled_capabilities=[*admin_api.TEAM_CAPS, "seo-audit"],
    )
    db_conn.commit()
    links = "".join(f"<a href='/p{i}'>Page {i}</a>" for i in range(1, 25))

    def _site(method: str, url: str, **kwargs: Any) -> SafeResponse:
        path = urlparse(url).path or "/"
        if path.endswith((".txt", ".xml")):
            return SafeResponse(status_code=404, headers={}, content=b"")
        html = f"<html><head><title>T {path}</title></head><body><h1>{path}</h1>{links}</body>"
        return SafeResponse(status_code=200, headers={}, content=html.encode("utf-8"))

    monkeypatch.setattr("engine.safe_http.safe_request", _site)
    with admin_api._client(monkeypatch) as client:
        hdrs = admin_api._login(client, team["admin_email"])
        resp = client.post(
            "/api/v1/audits/crawl",
            json={
                "workspace_id": str(team["workspace_id"]),
                "url": "https://example.com/",
                "max_pages": 200,
            },
            headers=hdrs,
        )
    assert resp.status_code == 200, resp.text
    report = resp.json()
    assert (report["pages_crawled"], report["max_pages"]) == (20, 20)
    assert report["site_audit_id"]
    assert report["grade"]


def test_studio_approval_creates_brief(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    envs = {
        name: _setup_approved_opportunity_env(
            db_conn, f"m1602{name}", opp_status="scored", with_brand=name != "none"
        )
        for name in ("brand", "none", "fail", "skip")
    }
    for env in envs.values():
        db.set_user_password_hash(
            db_conn,
            user_id=env["user_id"],
            password_hash=passwords.hash_password(admin_api.PASSWORD),
        )
        row = db_conn.execute("SELECT email FROM users WHERE id = %s", (env["user_id"],))
        env["email"] = row.fetchone()[0]  # type: ignore[index]
    db_conn.commit()
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    monkeypatch.setenv("APP_ENV", "test")
    from starlette.testclient import TestClient

    from engine.api.app import create_api_app

    def _no_llm(**kwargs: Any) -> dict[str, Any]:
        msg = "The writing model is not set up."
        raise RuntimeError(msg)

    results = {}
    with TestClient(create_api_app()) as client:
        for name, env in envs.items():
            if name == "fail":
                monkeypatch.setenv("APP_ENV", "development")
                monkeypatch.setattr(services, "generate_brief", _no_llm)
            hdrs = admin_api._login(client, env["email"])
            resp = client.post(
                f"/api/v1/ideas/{env['opportunity']['id']}/decide",
                json={
                    "workspace_id": str(env["workspace_id"]),
                    "decision": "rejected" if name == "skip" else "approved",
                },
                headers=hdrs,
            )
            assert resp.status_code == 200, resp.text
            results[name] = resp.json()

    brand = envs["brand"]
    brief = db.get_latest_brief_for_opportunity(
        db_conn, workspace_id=brand["workspace_id"], opportunity_id=brand["opportunity"]["id"]
    )
    assert brief is not None
    assert results["brand"]["status"] == "approved"
    assert results["brand"]["brief_id"] == str(brief["id"])
    assert results["none"]["status"] == "approved"
    assert "brief_id" not in results["none"]
    assert "brief_error" not in results["none"]
    assert results["fail"]["status"] == "approved"
    assert results["fail"]["brief_error"] == "The writing model is not set up."
    assert results["skip"]["status"] == "rejected"
    assert "brief_id" not in results["skip"]
