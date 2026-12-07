"""M16-01 Red->Green tests: Trusted Sources settings in the Studio API (F04, #28)."""

from __future__ import annotations

import uuid
from typing import Any

import pytest

from tests.test_m16_01_admin_api import _client, _login, team  # noqa: F401 - pytest fixture


def test_admin_adds_edits_and_toggles_sources(
    team: dict[str, Any],  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    ws = str(team["workspace_id"])
    q = f"?workspace_id={ws}"
    domain = f"news-{uuid.uuid4().hex[:6]}.example.com"
    source = {
        "workspace_id": ws,
        "name": "Shop News",
        "domain": domain,
        "url": f"https://{domain}/",
        "fetch_mode": "site_search",  # "feed" probes the feed URL over the network
        "tier": 2,
        "role": "news",
        "locales": ["en-US"],
        "topics": ["retail"],
    }
    with _client(monkeypatch) as client:
        hdrs = _login(client, team["admin_email"])
        created = client.post("/api/v1/admin/sources", json=source, headers=hdrs)
        assert created.status_code == 201, created.text
        source_id = created.json()["source"]["id"]

        mine = [
            s for s in client.get(f"/api/v1/sources{q}").json()["items"] if s["id"] == source_id
        ]
        assert [(s["name"], s["enabled"], s["tier"]) for s in mine] == [("Shop News", True, 2)]

        edited = client.post(
            "/api/v1/admin/sources",
            json=source | {"source_id": source_id, "name": "Shop News Daily"},
            headers=hdrs,
        )
        assert edited.status_code == 201, edited.text
        off = client.put(
            f"/api/v1/admin/sources/{source_id}/enabled",
            json={"workspace_id": ws, "enabled": False},
            headers=hdrs,
        )
        assert off.status_code == 200
        mine = [
            s for s in client.get(f"/api/v1/sources{q}").json()["items"] if s["id"] == source_id
        ]
        assert [(s["name"], s["enabled"]) for s in mine] == [("Shop News Daily", False)]

        duplicate = client.post("/api/v1/admin/sources", json=source, headers=hdrs)
        assert duplicate.status_code == 400
