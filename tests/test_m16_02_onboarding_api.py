"""M16-02 Red->Green tests: Studio 3-step first-boot Onboarding Wizard (#28)."""

from __future__ import annotations

import uuid

import pytest
from cryptography.fernet import Fernet
from starlette.testclient import TestClient

from engine import db, services
from engine.safe_http import SafeResponse
from tests.test_onboarding import isolated_empty_db

assert isolated_empty_db  # fixture imported for pytest
PASSWORD = "WizardPass!2026"  # noqa: S105
SITE = (
    b"<html lang='en'><head><title>Acme Optics | Eye care</title></head><body><h1>Eyes</h1></body>"
)


def _site(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("engine.safe_http.resolve_and_validate_host", lambda _h: ["93.184.216.34"])
    monkeypatch.setattr(
        "engine.onboarding.safe_request",
        lambda _m, url, **_kw: SafeResponse(
            status_code=404 if url.endswith("/robots.txt") else 200,
            headers={},
            content=b"" if url.endswith("/robots.txt") else SITE,
        ),
    )
    monkeypatch.setattr(
        "engine.safe_http.safe_request",
        lambda *_a, **_kw: SafeResponse(status_code=404, headers={}, content=b""),
    )


@pytest.mark.usefixtures("isolated_empty_db")
def test_first_boot_wizard_sets_up_workspace_and_signs_in(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from engine.api.app import create_api_app

    _site(monkeypatch)
    monkeypatch.setenv("APP_ENV", "development")
    body = {
        "email": "owner@acme.example",
        "password": PASSWORD,
        "workspace_name": "Acme Optics",
        "workspace_slug": "acme-optics",
        "enabled_capabilities": ["core-compliance", "seo-audit", "editorial-pipeline"],
        "preset_name": "pocket_free",
        "site_url": "https://acme.example",
    }
    with TestClient(create_api_app()) as client:
        setup = client.get("/api/v1/auth/setup")
        assert setup.status_code == 200, setup.text
        assert setup.json()["needed"] is True
        assert {p["name"] for p in setup.json()["presets"]} == {
            "pocket_free",
            "local_ollama",
            "pro_cloud",
        }
        assert "team-collab" in [c["slug"] for c in setup.json()["capabilities"]]

        done = client.post("/api/v1/auth/setup", json=body)
        assert done.status_code == 200, done.text
        ws_id = uuid.UUID(done.json()["workspace_id"])
        me = client.get("/api/v1/auth/me").json()
        assert [(w["slug"], w["role"]) for w in me["workspaces"]] == [("acme-optics", "admin")]

        assert client.get("/api/v1/auth/setup").json()["needed"] is False
        again = client.post("/api/v1/auth/setup", json={**body, "workspace_slug": "other"})
        assert again.status_code == 403

    with db.get_connection() as conn:
        assert set(services.get_enabled_capabilities(conn, workspace_id=ws_id)) == set(
            body["enabled_capabilities"]
        )
        ports = {r["port"] for r in db.list_workspace_integrations(conn, workspace_id=ws_id)}
        assert "publisher" in ports
        assert db.get_current_brand_profile(conn, workspace_id=ws_id) is not None


@pytest.mark.usefixtures("isolated_empty_db")
def test_first_boot_wizard_needs_a_password(monkeypatch: pytest.MonkeyPatch) -> None:
    from engine.api.app import create_api_app

    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.setenv("APP_ENCRYPTION_KEY", Fernet.generate_key().decode())
    with TestClient(create_api_app()) as client:
        resp = client.post(
            "/api/v1/auth/setup",
            json={"email": "a@b.example", "password": "", "workspace_name": "A"},
        )
        assert resp.status_code in (400, 422)
        assert client.get("/api/v1/auth/setup").json()["needed"] is True

        local_site = client.post(
            "/api/v1/auth/setup",
            json={
                "email": "a@b.example",
                "password": PASSWORD,
                "workspace_name": "A",
                "workspace_slug": "a-ws",
                "preset_name": "local_ollama",
                "llm_base_url": "http://ollama:11434/v1",
                "api_key": "sk-local-1",
                "site_url": "http://127.0.0.1/private",
            },
        )
        assert local_site.status_code == 200, local_site.text
        assert local_site.json()["seed_error"]
        assert client.get("/api/v1/auth/setup").json()["needed"] is False


def _setup_llm_settings(
    monkeypatch: pytest.MonkeyPatch, extra: dict[str, object], preset: str = "local_ollama"
) -> dict[str, object]:
    """Run first-boot setup with a preset (default `local_ollama`); return the llm settings."""
    from engine.api.app import create_api_app

    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.setenv("APP_ENCRYPTION_KEY", Fernet.generate_key().decode())
    monkeypatch.delenv("OLLAMA_BASE_URL", raising=False)
    body = {
        "email": "a@b.example",
        "password": PASSWORD,
        "workspace_name": "A",
        "workspace_slug": "a-ws",
        "preset_name": preset,
        **extra,
    }
    with TestClient(create_api_app()) as client:
        done = client.post("/api/v1/auth/setup", json=body)
    assert done.status_code == 200, done.text
    with db.get_connection() as conn:
        rows = db.list_workspace_integrations(
            conn, workspace_id=uuid.UUID(done.json()["workspace_id"])
        )
    return dict(next(r for r in rows if r["port"] == "llm")["settings"])


@pytest.mark.usefixtures("isolated_empty_db")
@pytest.mark.parametrize(
    ("extra", "base_url", "free_local"),
    [
        (
            {"llm_base_url": "http://ollama.example:11434/v1", "free_local": True},
            "http://ollama.example:11434/v1",
            True,
        ),
        (
            {"llm_base_url": "http://ollama.example:11434/v1"},
            "http://ollama.example:11434/v1",
            False,
        ),
        ({"free_local": True}, "http://localhost:11434/v1", True),
    ],
    ids=["set", "off-by-default", "without-address"],
)
def test_setup_stores_free_local_only_when_sent(
    monkeypatch: pytest.MonkeyPatch,
    extra: dict[str, object],
    base_url: str,
    free_local: bool,
) -> None:
    """#170: the wizard's free_local answer lands in the llm settings, and only then.

    Setup stores every non-secret field, so an address left empty keeps the default.
    """
    settings = _setup_llm_settings(monkeypatch, extra)
    assert settings["base_url"] == base_url
    assert settings["free_local"] is free_local


@pytest.mark.usefixtures("isolated_empty_db")
def test_setup_ignores_free_local_without_a_local_llm(monkeypatch: pytest.MonkeyPatch) -> None:
    """#170, #197: a preset whose LLM does not take `free_local` (`pro_cloud`) ignores it."""
    settings = _setup_llm_settings(monkeypatch, {"free_local": True}, "pro_cloud")
    assert "free_local" not in settings


@pytest.mark.usefixtures("isolated_empty_db")
def test_setup_keeps_free_local_for_any_preset_with_a_local_llm(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """#197: the gate keys on the preset's LLM plugin, not on the name `local_ollama`."""
    from engine.integrations import presets

    compat = {
        "name": "lan_compat",
        "label": "LAN OpenAI-compatible",
        "description": "Test preset",
        "ports": {"llm": "openai_compat"},
    }
    monkeypatch.setitem(presets.INTEGRATION_PRESETS, "lan_compat", compat)
    extra = {"llm_base_url": "http://192.168.1.20:8080/v1", "free_local": True}
    settings = _setup_llm_settings(monkeypatch, extra, "lan_compat")
    assert settings["free_local"] is True


@pytest.mark.usefixtures("isolated_empty_db")
def test_setup_reads_the_preset_name_as_presets_do(monkeypatch: pytest.MonkeyPatch) -> None:
    """#197: a padded, mixed-case name finds its preset, as `presets.get_preset` reads it."""
    settings = _setup_llm_settings(monkeypatch, {"free_local": True}, " Local_Ollama ")
    assert settings["free_local"] is True
