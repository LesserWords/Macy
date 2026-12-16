"""M18-06 S11 (#140): campaign research settings and the live monthly estimate."""

from __future__ import annotations

from typing import Any

import pytest

from engine import services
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
        assert resp.json() == {"estimate_usd": "58.50"}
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
