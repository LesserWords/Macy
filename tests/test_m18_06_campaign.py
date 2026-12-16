"""M18-06 S11 (#140): campaign research settings and the live monthly estimate."""

from __future__ import annotations

import uuid
from typing import Any

import psycopg
import pytest

from engine import db, services
from engine.contracts import CampaignConfig
from tests.test_m16_01_admin_api import _client, _login, team  # noqa: F401 - pytest fixture
from tests.test_m16_01_campaign_brand_api import _campaign

RESEARCH = {
    "candidate_themes_count": 20,
    "research_depth": "deep",
    "auto_widen_window": False,
    "image_briefs": False,
    "max_per_source": 4,
    "pillars": ["pricing", "onboarding"],
    "goal": "conversion",
    "cta_intensity_limits": {"TOFU": "low", "MOFU": "low", "BOFU": "medium"},
}


def test_estimate_route_matches_service(
    team: dict[str, Any],  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    ws = str(team["workspace_id"])
    with _client(monkeypatch) as client:
        _login(client, team["viewer_email"])
        resp = client.get(
            "/api/v1/campaign/estimate",
            params={
                "workspace_id": ws,
                "articles_per_week": 3,
                "candidate_themes_count": 20,
                "research_depth": "deep",
            },
        )
        assert resp.status_code == 200, resp.text
        # 3 x (6.00 + 1.50) x 1.125 image briefs + 10.00 x (20 / 10) x 1.80 = 61.31
        # No llm app: runs fall back to OpenRouter, which reports real costs.
        assert resp.json() == {
            "estimate_usd": "61.31",
            "basis": "fixed_rates",
            "cost_tracked": True,
        }
        no_images = client.get(
            "/api/v1/campaign/estimate",
            params={
                "workspace_id": ws,
                "articles_per_week": 3,
                "candidate_themes_count": 20,
                "research_depth": "deep",
                "image_briefs": "false",
            },
        )
        assert no_images.json()["estimate_usd"] == "58.50"
        assert no_images.json()["estimate_usd"] == str(
            services.estimate_monthly_cost(
                3, candidate_themes_count=20, research_depth="deep", image_briefs=False
            )
        )
        bad = client.get(
            "/api/v1/campaign/estimate",
            params={"workspace_id": ws, "articles_per_week": 3, "candidate_themes_count": 40},
        )
        assert bad.status_code == 400


def test_campaign_saves_research_and_advanced_keys(
    team: dict[str, Any],  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    ws = str(team["workspace_id"])
    body = _campaign(ws, locale="pt-BR", market="BR", config=RESEARCH)
    with _client(monkeypatch) as client:
        hdrs = _login(client, team["admin_email"])
        saved = client.put("/api/v1/admin/campaign", json=body, headers=hdrs)
        assert saved.status_code == 200, saved.text
        got = client.get(f"/api/v1/campaign?workspace_id={ws}").json()["campaign"]
        assert (got["locale"], got["market"]) == ("pt-BR", "BR")
        assert {k: got["config"][k] for k in RESEARCH} == RESEARCH


def test_viewer_cannot_save_research_settings(
    team: dict[str, Any],  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    ws = str(team["workspace_id"])
    with _client(monkeypatch) as client:
        hdrs = _login(client, team["viewer_email"])
        denied = client.put(
            "/api/v1/admin/campaign", json=_campaign(ws, config=RESEARCH), headers=hdrs
        )
        assert denied.status_code == 403
        assert denied.json()["code"] == "PERMISSION_DENIED"
        assert client.get(f"/api/v1/campaign?workspace_id={ws}").json()["campaign"] is None


def _set_llm(conn: psycopg.Connection[Any], ws: Any, user: Any, plugin: str | None) -> None:
    if plugin is None:
        db.delete_workspace_integrations(conn, workspace_id=ws, ports=["llm"])
    else:
        db.upsert_workspace_integration(
            conn,
            workspace_id=ws,
            port="llm",
            plugin=plugin,
            settings={},
            secrets=None,
            updated_by=user,
        )
    conn.commit()


def test_estimate_cost_tracked_only_when_llm_reports_real_cost(
    team: dict[str, Any],  # noqa: F811
    db_conn: psycopg.Connection[Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    ws_id, admin = team["workspace_id"], team["admin"]
    query: dict[str, str | int] = {"workspace_id": str(ws_id), "articles_per_week": 2}
    parent_slug = f"ws-m18-06-parent-{uuid.uuid4().hex[:8]}"
    parent = services.create_workspace(db_conn, slug=parent_slug, name="Parent")["workspace_id"]
    services.add_workspace_owner(db_conn, workspace_slug=parent_slug, email=team["admin_email"])
    with _client(monkeypatch) as client:
        _login(client, team["viewer_email"])

        def tracked() -> object:
            return client.get("/api/v1/campaign/estimate", params=query).json().get("cost_tracked")

        # No llm app: runs fall back to OpenRouter, which reports real costs.
        _set_llm(db_conn, ws_id, admin, None)
        assert tracked() is True
        for plugin, expected in (("fake", False), ("openrouter", True)):
            _set_llm(db_conn, ws_id, admin, plugin)
            assert tracked() is expected, plugin

        # Inherited from a parent workspace (ADR-046): the parent's app decides.
        _set_llm(db_conn, ws_id, admin, None)
        db.upsert_integration_link(
            db_conn, workspace_id=ws_id, port="llm", parent_workspace_id=parent, created_by=admin
        )
        for plugin, expected in (("fake", False), ("openrouter", True)):
            _set_llm(db_conn, parent, admin, plugin)
            assert tracked() is expected, f"parent {plugin}"


def test_stored_cta_limits_in_any_case_keep_research_settings(
    team: dict[str, Any],  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    stored = {
        "candidate_themes_count": 20,
        "research_depth": "deep",
        "cta_intensity_limits": {"tofu": "Low", " Bofu ": "HIGH"},
    }
    cfg = CampaignConfig.model_validate(stored)
    assert (cfg.candidate_themes_count, cfg.research_depth) == (20, "deep")
    assert cfg.cta_intensity_limits == {"TOFU": "low", "BOFU": "high"}

    ws = str(team["workspace_id"])
    with _client(monkeypatch) as client:
        hdrs = _login(client, team["admin_email"])
        saved = client.put(
            "/api/v1/admin/campaign", json=_campaign(ws, config=stored), headers=hdrs
        )
        assert saved.status_code == 200, saved.text
        assert saved.json()["campaign"]["config"]["cta_intensity_limits"] == {
            "TOFU": "low",
            "BOFU": "high",
        }


@pytest.mark.parametrize(
    "limits", [{"TOFU": "extreme"}, {"XOFU": "low"}, {"TOFU": "low", "MOFU": 3}, "low"]
)
def test_cta_intensity_limits_are_validated(
    team: dict[str, Any],  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
    limits: Any,
) -> None:
    ws = str(team["workspace_id"])
    body = _campaign(ws, config={"cta_intensity_limits": limits})
    with _client(monkeypatch) as client:
        hdrs = _login(client, team["admin_email"])
        resp = client.put("/api/v1/admin/campaign", json=body, headers=hdrs)
        assert resp.status_code == 400, resp.text
