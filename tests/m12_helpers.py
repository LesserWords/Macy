"""Shared setup and test double helpers for M12 test suites."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

import psycopg

from engine import db
from engine.integrations.fakes import FakeLLM


class CountingLLM(FakeLLM):
    """FakeLLM that counts total completion calls per instance."""

    def __init__(self) -> None:
        super().__init__()
        self.calls = 0

    def complete(self, prompt: str, schema: type[Any] | None = None) -> dict[str, Any]:
        self.calls += 1
        return super().complete(prompt, schema=schema)


def create_m12_workspace_owner_and_brand(
    conn: psycopg.Connection[Any],
    *,
    slug_prefix: str,
    workspace_prefix: str,
    owner_name: str,
    brand_payload: dict[str, Any],
) -> tuple[uuid.UUID, str, uuid.UUID, str]:
    """Seed an isolated M12 workspace, owner user membership, and brand profile."""
    slug = f"{slug_prefix}-{uuid.uuid4().hex[:8]}"
    ws_id = db.create_workspace(
        conn,
        slug=slug,
        name=f"{workspace_prefix} {slug}",
        industry_pack="general",
    )
    owner = db.create_or_get_user(
        conn,
        email=f"{slug_prefix}-{uuid.uuid4().hex[:8]}@example.com",
        name=owner_name,
    )
    user_id = uuid.UUID(str(owner["user_id"]))
    db.create_membership(conn, workspace_id=ws_id, user_id=user_id, role="owner")
    db.save_brand_profile(
        conn,
        workspace_id=ws_id,
        schema_version=1,
        payload=brand_payload,
        created_by=user_id,
    )
    return ws_id, slug, user_id, str(owner["email"])


def create_m12_run(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    campaign_id: uuid.UUID,
    user_id: uuid.UUID,
    run_cap_usd: Decimal = Decimal("50.00"),
) -> uuid.UUID:
    """Create a manual 7-day run record for M12 discovery/brief tests."""
    now = datetime.now(UTC)
    return db.create_run(
        conn,
        workspace_id=workspace_id,
        campaign_id=campaign_id,
        trigger="manual",
        window_start=now - timedelta(days=7),
        window_end=now,
        run_cap_usd=run_cap_usd,
        code_version="engine-test",
        pack_version="pack-test",
        created_by=user_id,
    )
