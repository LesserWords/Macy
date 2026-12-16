"""M16-02 Red->Green tests: Studio Connected Apps (#28)."""

from __future__ import annotations

from typing import Any

import pytest
from cryptography.fernet import Fernet

from engine.integrations.presets import INTEGRATION_PRESETS
from tests import test_m16_01_admin_api as admin_api

team = admin_api.team
SECRET = "sk-or-studio-secret-123"  # noqa: S105


def test_connected_apps_never_return_secrets(
    team: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("APP_ENCRYPTION_KEY", Fernet.generate_key().decode())
    ws = str(team["workspace_id"])
    with admin_api._client(monkeypatch) as client:
        hdrs = admin_api._login(client, team["admin_email"])
        saved = client.put(
            "/api/v1/admin/integrations/llm",
            json={"workspace_id": ws, "plugin": "openrouter", "secrets": {"api_key": SECRET}},
            headers=hdrs,
        )
        assert saved.status_code == 200, saved.text
        admin_api._login(client, team["editor_email"])
        listed = client.get(f"/api/v1/integrations?workspace_id={ws}")

    assert listed.status_code == 200, listed.text
    for text in (saved.text, listed.text):
        assert SECRET not in text
        assert "masked_secrets" not in text
    body = listed.json()
    llm = next(i for i in body["items"] if i["port"] == "llm")
    assert (llm["plugin"], llm["secret_set"]) == ("openrouter", {"api_key": True})
    assert {p["name"] for p in body["presets"]} == {"pocket_free", "local_ollama", "pro_cloud"}
    assert "openrouter" in [p["plugin"] for p in body["ports"]["llm"]]


def test_presets_apply_and_test_connection_reports_status(
    team: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("APP_ENCRYPTION_KEY", Fernet.generate_key().decode())
    ws = str(team["workspace_id"])
    with admin_api._client(monkeypatch) as client:
        hdrs = admin_api._login(client, team["admin_email"])

        def _preset(name: str) -> int:
            resp = client.post(
                "/api/v1/admin/integrations/preset",
                json={"workspace_id": ws, "preset_name": name},
                headers=hdrs,
            )
            return resp.status_code

        def _test(port: str) -> dict[str, Any]:
            resp = client.post(
                f"/api/v1/admin/integrations/{port}/test", json={"workspace_id": ws}, headers=hdrs
            )
            assert resp.status_code == 200, resp.text
            return dict(resp.json())

        assert _preset("pocket_free") == 200
        items = client.get(f"/api/v1/integrations?workspace_id={ws}").json()["items"]
        assert {i["port"]: i["plugin"] for i in items} == INTEGRATION_PRESETS["pocket_free"][
            "ports"
        ]
        assert _test("extractor")["ok"] is True

        assert _preset("local_ollama") == 200
        assert _test("llm")["ok"] is True  # localhost is free; Test skips the public-host check
        monkeypatch.setenv("OLLAMA_BASE_URL", "http://no-such-host.invalid:11434/v1")
        assert _preset("local_ollama") == 200  # the preset saves the address it resolves
        failed = _test("llm")
        assert failed["ok"] is False
        assert "Unknown cost" in failed["message"]
        assert _preset("no_such_preset") == 400

        items = client.get(f"/api/v1/integrations?workspace_id={ws}").json()["items"]
        assert next(i for i in items if i["port"] == "extractor")["last_test_ok"] is True
