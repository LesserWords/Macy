"""M16-01 Red->Green tests: friendly campaign schedule/strategy and Brand Voice settings (#28)."""

from __future__ import annotations

from typing import Any

import pytest

from tests.test_m16_01_admin_api import _client, _login, team  # noqa: F401 - pytest fixture

GROWTH = {
    "novelty": 15,
    "audience_fit": 20,
    "brand_fit": 15,
    "competitor_gap": 25,
    "trend": 15,
    "urgency": 10,
}


def _campaign(ws: str, **over: Any) -> dict[str, Any]:
    return {
        "workspace_id": ws,
        "name": "Default Campaign",
        "locale": "en-US",
        "market": "US",
        "articles_per_week": 2,
        "schedule_cron": "0 9 * * 1",
        "monthly_cap_usd": 25,
        "run_cap_usd": 5,
        "config": {"scoring_weights": GROWTH},
    } | over


def test_campaign_saves_friendly_schedule_and_strategy_weights(
    team: dict[str, Any],  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    ws = str(team["workspace_id"])
    with _client(monkeypatch) as client:
        hdrs = _login(client, team["admin_email"])
        saved = client.put("/api/v1/admin/campaign", json=_campaign(ws), headers=hdrs)
        assert saved.status_code == 200, saved.text
        got = client.get(f"/api/v1/campaign?workspace_id={ws}").json()["campaign"]
        assert got["schedule_cron"] == "0 9 * * 1"
        assert got["config"]["scoring_weights"] == GROWTH

        # Editing keeps one campaign.
        again = _campaign(ws, campaign_id=got["id"], schedule_cron="30 8 * * 1,3,5")
        assert client.put("/api/v1/admin/campaign", json=again, headers=hdrs).status_code == 200
        got = client.get(f"/api/v1/campaign?workspace_id={ws}").json()["campaign"]
        assert got["schedule_cron"] == "30 8 * * 1,3,5"

        bad_weights = _campaign(ws, config={"scoring_weights": GROWTH | {"urgency": 0}})
        assert (
            client.put("/api/v1/admin/campaign", json=bad_weights, headers=hdrs).status_code == 400
        )
        bad_cron = _campaign(ws, schedule_cron="every monday")
        assert client.put("/api/v1/admin/campaign", json=bad_cron, headers=hdrs).status_code == 400


def test_brand_voice_chips_and_yaml_roundtrip(
    team: dict[str, Any],  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    ws = str(team["workspace_id"])
    q = f"?workspace_id={ws}"
    profile = {
        "voice": "Warm and direct",
        "positioning": "Practical growth help for small shops",
        "prohibited_phrases": ["cheapest", "guaranteed results"],
    }
    with _client(monkeypatch) as client:
        hdrs = _login(client, team["admin_email"])
        saved = client.put(
            "/api/v1/admin/brand", json={"workspace_id": ws, "profile": profile}, headers=hdrs
        )
        assert saved.status_code == 200, saved.text
        brand = client.get(f"/api/v1/brand{q}").json()["brand"]
        assert brand["payload"]["prohibited_phrases"] == ["cheapest", "guaranteed results"]

        exported = client.get(f"/api/v1/brand/yaml{q}").json()["yaml"]
        assert "guaranteed results" in exported
        changed = exported.replace("Warm and direct", "Calm and expert")
        imported = client.post(
            "/api/v1/admin/brand/yaml",
            json={"workspace_id": ws, "yaml_text": changed},
            headers=hdrs,
        )
        assert imported.status_code == 200, imported.text
        assert client.get(f"/api/v1/brand{q}").json()["brand"]["payload"]["voice"] == (
            "Calm and expert"
        )

        blank = client.put(
            "/api/v1/admin/brand",
            json={"workspace_id": ws, "profile": {"voice": "", "positioning": "x"}},
            headers=hdrs,
        )
        assert blank.status_code == 400
