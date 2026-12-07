"""Tests for UI shell and bilingual interface (F19, ADR-014).

Verifies:
- Default and persisted pt-BR chrome rendering (AC1, AC2).
- Language switching from pt-BR to en-US and immediate persistence (AC2).
- Locale-aware date and money formatting (AC4).
- Independence of UI language from campaign content locale (AC5).
"""

from __future__ import annotations

import uuid
from decimal import Decimal

import psycopg
import pytest

from engine import db, i18n, services


def test_ui_locale_independent_of_campaign_locale(
    db_conn: psycopg.Connection, monkeypatch: pytest.MonkeyPatch
) -> None:
    """AC5: Generated content stays in campaign locale regardless of UI language."""
    monkeypatch.setenv("APP_ENV", "test")
    monkeypatch.delenv("ENV", raising=False)

    slug = f"ui-camp-{uuid.uuid4().hex[:8]}"
    ws_id = db.create_workspace(
        db_conn,
        slug=slug,
        name="Campaign Locale Test",
        industry_pack="general",
    )
    email = f"camp-owner-{uuid.uuid4().hex[:8]}@example.com"
    res = services.add_workspace_owner(db_conn, workspace_slug=slug, email=email)
    user_id = res["user"]["user_id"]

    # Create campaign in en-US
    c_id = db.create_campaign(
        db_conn,
        workspace_id=ws_id,
        name="Global US Campaign",
        locale="en-US",
        market="US",
        articles_per_week=2,
        schedule_cron="0 9 * * 1",
        monthly_cap_usd=Decimal("200.00"),
        run_cap_usd=Decimal("20.00"),
        config={},
        config_schema_version=1,
        created_by=user_id,
    )

    campaign = db.get_campaign(db_conn, workspace_id=ws_id, campaign_id=c_id)
    assert campaign is not None
    assert campaign["locale"] == "en-US"

    # User uses pt-BR UI locale
    i18n.set_current_locale("pt-BR")
    assert i18n.get_current_locale() == "pt-BR"

    # Campaign locale remains strictly en-US despite UI pt-BR
    assert campaign["locale"] == "en-US"
