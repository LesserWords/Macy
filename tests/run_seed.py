"""Seed a workspace with an owner, a campaign and one run (shared by the issue tests)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

import psycopg

from engine import db


def seed_run(conn: psycopg.Connection[Any], *, industry_pack: str) -> dict[str, Any]:
    """Return workspace_id, user_id and the stored run row of a fresh workspace."""
    tag = uuid.uuid4().hex[:8]
    user_id = db.create_or_get_user(conn, email=f"seed-{tag}@example.com", name="Seed")["user_id"]
    ws_id = db.create_workspace(
        conn, slug=f"seed-ws-{tag}", name="Seed workspace", industry_pack=industry_pack
    )
    db.create_membership(conn, workspace_id=ws_id, user_id=user_id, role="owner")
    campaign_id = db.create_campaign(
        conn,
        workspace_id=ws_id,
        name="Seed campaign",
        locale="pt-BR",
        market="BR",
        articles_per_week=1,
        schedule_cron="0 10 * * 2",
        monthly_cap_usd=Decimal("90.00"),
        run_cap_usd=Decimal("9.00"),
        config={"auto_widen_window": False},
        config_schema_version=1,
        created_by=user_id,
    )
    now = datetime(2026, 11, 5, 12, 0, tzinfo=UTC)
    run_id = db.create_run(
        conn,
        workspace_id=ws_id,
        campaign_id=campaign_id,
        trigger="manual",
        window_start=now - timedelta(days=7),
        window_end=now,
        run_cap_usd=Decimal("9.00"),
        code_version="sha-seed",
        pack_version="pack-seed",
        created_by=user_id,
    )
    run = db.get_run(conn, workspace_id=ws_id, run_id=run_id)
    assert run is not None
    return {"workspace_id": ws_id, "user_id": user_id, "run": run}
