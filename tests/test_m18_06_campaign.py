"""M18-06 S11 (#140): campaign research settings and the live monthly estimate."""

from __future__ import annotations

from typing import Any

import psycopg
import pytest

from engine import db, services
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
        # 3 x (6.00 + 1.50) + 10.00 x (20 / 10) x 1.80 = 58.50
        assert resp.json() == {
            "estimate_usd": "58.50",
            "basis": "fixed_rates",
            "cost_tracked": False,
        }
        assert resp.json()["estimate_usd"] == str(
            services.estimate_monthly_cost(3, candidate_themes_count=20, research_depth="deep")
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


def test_estimate_cost_tracked_only_when_llm_reports_real_cost(
    team: dict[str, Any],  # noqa: F811
    db_conn: psycopg.Connection[Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    ws = str(team["workspace_id"])
    query: dict[str, str | int] = {"workspace_id": ws, "articles_per_week": 2}
    with _client(monkeypatch) as client:
        _login(client, team["viewer_email"])
        for plugin, tracked in (("fake", False), ("openrouter", True)):
            db.upsert_workspace_integration(
                db_conn,
                workspace_id=team["workspace_id"],
                port="llm",
                plugin=plugin,
                settings={},
                secrets=None,
                updated_by=team["admin"],
            )
            db_conn.commit()
            got = client.get("/api/v1/campaign/estimate", params=query).json()
            assert got["cost_tracked"] is tracked, plugin


@pytest.mark.parametrize(
    "limits", [{"TOFU": "extreme"}, {"XOFU": "low"}, {"TOFU": "low", "MOFU": 3}]
)
def test_cta_intensity_limits_are_validated(
    team: dict[str, Any],  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
    limits: dict[str, Any],
) -> None:
    ws = str(team["workspace_id"])
    body = _campaign(ws, config={"cta_intensity_limits": limits})
    with _client(monkeypatch) as client:
        hdrs = _login(client, team["admin_email"])
        resp = client.put("/api/v1/admin/campaign", json=body, headers=hdrs)
        assert resp.status_code == 400, resp.text
