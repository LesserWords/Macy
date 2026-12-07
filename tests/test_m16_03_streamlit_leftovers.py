"""M16-03 Red->Green tests: Studio saves the UI language; Streamlit leftovers are gone (#28)."""

from __future__ import annotations

import uuid
from decimal import Decimal
from pathlib import Path
from typing import Any

import psycopg
import pytest
from starlette.testclient import TestClient

from engine import db, passwords, services

ROOT = Path(__file__).resolve().parent.parent
PASSWORD = "LocalePass!2026"  # noqa: S105


def test_gettext_catalogs_are_gone() -> None:
    assert not (ROOT / "engine" / "i18n.py").exists()
    assert not (ROOT / "locales").exists()
    assert not (ROOT / "scripts" / "check_translations.py").exists()
    assert "babel" not in (ROOT / "pyproject.toml").read_text(encoding="utf-8").lower()
    assert "check-translations" not in (ROOT / ".pre-commit-config.yaml").read_text(
        encoding="utf-8"
    )
    assert "locales" not in (ROOT / "infra" / "Dockerfile").read_text(encoding="utf-8")


def test_live_suite_probes_studio() -> None:
    for path in (ROOT / "tests").glob("test_live_e2e_*.py"):
        text = path.read_text(encoding="utf-8")
        assert "_stcore" not in text, path.name
        assert "8501" not in text, path.name


def test_studio_saves_the_ui_language(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    from engine.api.app import create_api_app

    slug = f"ws-locale-{uuid.uuid4().hex[:8]}"
    ws_id = services.create_workspace(db_conn, slug=slug, name="Locale")["workspace_id"]
    email = f"locale-{uuid.uuid4().hex[:6]}@example.com"
    user_id = services.add_workspace_owner(db_conn, workspace_slug=slug, email=email)["user"][
        "user_id"
    ]
    db.set_user_password_hash(
        db_conn, user_id=user_id, password_hash=passwords.hash_password(PASSWORD)
    )
    campaign_id = db.create_campaign(
        db_conn,
        workspace_id=ws_id,
        name="BR campaign",
        locale="pt-BR",
        market="BR",
        articles_per_week=1,
        schedule_cron="0 9 * * 1",
        monthly_cap_usd=Decimal("20.00"),
        run_cap_usd=Decimal("5.00"),
        config={},
        config_schema_version=1,
        created_by=user_id,
    )
    db_conn.commit()
    monkeypatch.setenv("APP_ENV", "development")
    with TestClient(create_api_app()) as client:
        client.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD})
        assert client.get("/api/v1/auth/me").json()["user"]["ui_locale"] == "pt-BR"
        csrf = {"X-CSRF-Token": client.cookies.get("macy_csrf") or ""}

        saved = client.put("/api/v1/auth/me/locale", json={"ui_locale": "en-US"}, headers=csrf)
        assert saved.status_code == 200, saved.text
        assert client.get("/api/v1/auth/me").json()["user"]["ui_locale"] == "en-US"

        bad = client.put("/api/v1/auth/me/locale", json={"ui_locale": "fr-FR"}, headers=csrf)
        assert bad.status_code in (400, 422)
        no_csrf = client.put("/api/v1/auth/me/locale", json={"ui_locale": "pt-BR"})
        assert no_csrf.status_code == 403
    user = db.get_user_by_email(db_conn, email=email)
    assert user is not None
    assert user["ui_locale"] == "en-US"
    campaign = db.get_campaign(db_conn, workspace_id=ws_id, campaign_id=campaign_id)
    assert campaign is not None
    assert campaign["locale"] == "pt-BR"
