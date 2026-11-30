"""Tests for M12-03: CLI, MCP, Admin UI QOL surfaces, i18n, and offline E2E flow."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any
from unittest.mock import patch

import psycopg
import pytest

import app as ui_app
from engine import cli, db, services
from engine.contracts import ResearchRecord
from engine.integrations.fakes import FakeFeedSource
from engine.mcp.auth import BriefRequest, ResearchRequest
from engine.mcp.mock_store import DEMO_APPROVED_OPP_ID, DEMO_OWNER_ID, DEMO_WS_ID, MockStore
from engine.mcp.server import create_mcp_server


def _seed_m12_surface_env(
    conn: psycopg.Connection[Any],
    *,
    candidate_themes_count: int = 15,
    research_depth: str = "shallow",
) -> dict[str, Any]:
    slug = f"ws-m12-03-{uuid.uuid4().hex[:8]}"
    ws_id = db.create_workspace(conn, slug=slug, name=f"M12-03 {slug}", industry_pack="general")
    owner = db.create_or_get_user(
        conn, email=f"m12-03-{uuid.uuid4().hex[:8]}@example.com", name="M12-03 Owner"
    )
    user_id = uuid.UUID(str(owner["user_id"]))
    db.create_membership(conn, workspace_id=ws_id, user_id=user_id, role="owner")
    db.save_brand_profile(
        conn,
        workspace_id=ws_id,
        schema_version=1,
        payload={
            "voice": "Practical B2B advisory voice",
            "positioning": "Cloud ERP suite for growing operations",
            "capabilities": ["Inventory sync", "Billing workflows"],
            "prohibited_claims": ["Zero downtime guaranteed"],
            "prohibited_phrases": ["magic fix"],
            "cta_rules": ["Book an architecture walkthrough"],
        },
        created_by=user_id,
    )
    camp = services.save_campaign(
        conn,
        workspace_id=ws_id,
        user_id=user_id,
        locale="en-US",
        market="US",
        articles_per_week=2,
        schedule_cron="0 9 * * 1",
        monthly_cap_usd=Decimal("300.00"),
        run_cap_usd=Decimal("50.00"),
        config={
            "candidate_themes_count": candidate_themes_count,
            "research_depth": research_depth,
            "auto_widen_window": True,
        },
        name="M12-03 Surface Campaign",
    )
    return {
        "workspace_id": ws_id,
        "slug": slug,
        "user_id": user_id,
        "email": owner["email"],
        "campaign_id": camp["id"],
    }


def test_cli_run_week_and_brief_flags_and_bounds(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """CLI run-week --themes/--depth and brief --depth validate cleanly and forward options."""
    captured_week: dict[str, Any] = {}
    captured_brief: dict[str, Any] = {}

    def _fake_run_week(**kwargs: Any) -> dict[str, Any]:
        captured_week.update(kwargs)
        return {"id": str(uuid.uuid4()), "status": "completed", "cost_usd": "0.02"}

    def _fake_brief(**kwargs: Any) -> dict[str, Any]:
        captured_brief.update(kwargs)
        return {
            "id": str(uuid.uuid4()),
            "version": 1,
            "primary_keyword": "cloud erp automation",
            "research_depth": kwargs.get("research_depth"),
        }

    ws_id = uuid.uuid4()
    owner_id = uuid.uuid4()
    opp_id = uuid.uuid4()

    with patch.object(services, "run_week", side_effect=_fake_run_week):
        rc = cli.main(
            [
                "run-week",
                "demo-ws",
                "--themes",
                "20",
                "--depth",
                "shallow",
                "--offline",
            ]
        )
    assert rc == 0
    assert captured_week["candidate_themes_count"] == 20
    assert captured_week["research_depth"] == "shallow"

    for bad_args in (
        ["run-week", "demo-ws", "--themes", "4"],
        ["run-week", "demo-ws", "--themes", "31"],
        ["run-week", "demo-ws", "--depth", "ultra"],
        ["brief", "--workspace", "demo-ws", "--topic-id", str(opp_id), "--depth", "ultra"],
    ):
        with pytest.raises(SystemExit) as exc_info:
            cli.main(bad_args)
        assert exc_info.value.code == 2

    with (
        patch.object(cli, "_resolve_workspace_and_owner", return_value=(ws_id, owner_id)),
        patch.object(services, "get_or_create_mcp_brief", side_effect=_fake_brief),
    ):
        brc = cli.main(
            [
                "brief",
                "--workspace",
                "demo-ws",
                "--topic-id",
                str(opp_id),
                "--depth",
                "deep",
                "--offline",
                "--json",
            ]
        )
    assert brc == 0
    assert captured_brief["research_depth"] == "deep"


def test_mcp_mock_store_and_tools_support_theme_pool_and_depth(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """MockStore & MCP tools accept max_themes, limit, and research_depth consistently."""
    monkeypatch.setenv("APP_ENV", "development")
    store = MockStore()
    res = store.run_research(
        ResearchRequest(
            workspace_id=DEMO_WS_ID,
            user_id=DEMO_OWNER_ID,
            max_themes=20,
            research_depth="shallow",
        )
    )
    assert res["target_themes_count"] == 20
    assert res["research_depth"] == "shallow"

    with pytest.raises(ValueError, match="between 5 and 30"):
        store.run_research(
            ResearchRequest(
                workspace_id=DEMO_WS_ID,
                user_id=DEMO_OWNER_ID,
                max_themes=4,
            )
        )

    topics_default = store.list_topics_for_approval(
        workspace_id=DEMO_WS_ID,
        user_id=DEMO_OWNER_ID,
        limit=None,
    )
    assert isinstance(topics_default, list)

    brief_res = store.get_or_create_brief(
        BriefRequest(
            workspace_id=DEMO_WS_ID,
            opportunity_id=DEMO_APPROVED_OPP_ID,
            user_id=DEMO_OWNER_ID,
            force_regenerate=True,
            research_depth="deep",
        )
    )
    assert brief_res["research_depth"] == "deep"
    assert "hydration_fallback" in brief_res

    bundle = create_mcp_server(mock=True, transport="stdio")
    tool_names = set(bundle.mcp._tool_manager._tools.keys())
    assert {
        "macy_research_topic",
        "macy_list_topics_awaiting_approval",
        "macy_get_editorial_brief",
    } <= tool_names


def test_mcp_db_tools_forward_max_themes_default_limit_and_depth(
    db_conn: psycopg.Connection[Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """DB-backed MCP research, approval listing, and brief tools support M12 params."""
    monkeypatch.setenv("APP_ENV", "development")
    env = _seed_m12_surface_env(db_conn, candidate_themes_count=18, research_depth="standard")
    ws_id = env["workspace_id"]
    user_id = env["user_id"]
    db.create_source(
        db_conn,
        workspace_id=ws_id,
        industry_pack="general",
        name="Ops Feed",
        domain="opsfeed.example.com",
        url="https://opsfeed.example.com",
        feed_url="https://opsfeed.example.com/rss.xml",
        fetch_mode="feed",
        tier=1,
        role="news",
        locales=["en-US"],
        topics=["erp"],
        enabled=True,
    )

    research_out = services.run_mcp_research(
        db_conn,
        workspace_id=ws_id,
        user_id=user_id,
        max_themes=20,
        research_depth="shallow",
        offline=True,
    )
    assert research_out["target_themes_count"] == 20
    assert research_out["research_depth"] == "shallow"

    scored = services.score_mcp_topics(
        db_conn,
        workspace_id=ws_id,
        user_id=user_id,
        run_id=research_out["run_id"],
        offline=True,
    )
    assert scored["target_themes_count"] == 20
    assert scored["research_depth"] == "shallow"

    listed = services.list_topics_for_approval(
        db_conn,
        workspace_id=ws_id,
        user_id=user_id,
        run_id=research_out["run_id"],
        limit=None,
    )
    assert len(listed) <= 20
    assert len(listed) >= 1

    opp_id = uuid.UUID(str(listed[0]["id"]))
    services.decide_topic(
        db_conn,
        workspace_id=ws_id,
        opportunity_id=opp_id,
        decision="approved",
        user_id=user_id,
    )
    brief_out = services.get_or_create_mcp_brief(
        db_conn,
        workspace_id=ws_id,
        opportunity_id=opp_id,
        user_id=user_id,
        offline=True,
        research_depth="deep",
    )
    assert brief_out["research_depth"] == "deep"


def test_app_qol_helpers_and_filters(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Admin UI helpers extract M12 defaults, warn on costly configs, and filter shortlists."""
    default_vals = ui_app._extract_campaign_defaults(None)
    assert default_vals["candidate_themes_count"] == 10
    assert default_vals["research_depth"] == "standard"
    assert default_vals["auto_widen_window"] is True

    custom_vals = ui_app._extract_campaign_defaults(
        {
            "id": uuid.uuid4(),
            "name": "Custom",
            "locale": "en-US",
            "market": "US",
            "articles_per_week": 3,
            "schedule_cron": "0 8 * * 1",
            "monthly_cap_usd": Decimal("250.00"),
            "run_cap_usd": Decimal("40.00"),
            "config": {
                "candidate_themes_count": 25,
                "research_depth": "deep",
                "auto_widen_window": False,
                "max_per_source": 6,
            },
        }
    )
    assert custom_vals["candidate_themes_count"] == 25
    assert custom_vals["research_depth"] == "deep"
    assert custom_vals["auto_widen_window"] is False
    assert custom_vals["max_per_source"] == 6

    assert ui_app._should_warn_high_discovery_cost(20, "deep") is True
    assert ui_app._should_warn_high_discovery_cost(19, "deep") is False
    assert ui_app._should_warn_high_discovery_cost(30, "shallow") is False

    items = [
        {"id": "1", "is_recommended": True, "already_covered": False, "status": "scored"},
        {"id": "2", "is_recommended": False, "already_covered": True, "status": "scored"},
        {"id": "3", "is_recommended": False, "already_covered": False, "status": "approved"},
        {"id": "4", "is_recommended": False, "already_covered": False, "status": "rejected"},
    ]
    assert [i["id"] for i in ui_app._filter_opportunity_items(items, "All", False)] == [
        "1",
        "2",
        "3",
        "4",
    ]
    assert [i["id"] for i in ui_app._filter_opportunity_items(items, "All", True)] == [
        "1",
        "3",
        "4",
    ]
    assert [i["id"] for i in ui_app._filter_opportunity_items(items, "Recommended", False)] == ["1"]
    assert [i["id"] for i in ui_app._filter_opportunity_items(items, "Already Covered", False)] == [
        "2"
    ]
    assert [i["id"] for i in ui_app._filter_opportunity_items(items, "Approved", False)] == ["3"]
    assert [i["id"] for i in ui_app._filter_opportunity_items(items, "Rejected", False)] == ["4"]


def test_offline_e2e_15_shallow_themes_bulk_reject_and_deep_brief_override(
    db_conn: psycopg.Connection[Any],
) -> None:
    """Offline E2E: 15 shallow themes -> Gate 1 > 10 items -> deep approve -> bulk reject."""
    env = _seed_m12_surface_env(db_conn, candidate_themes_count=15, research_depth="shallow")
    ws_id = env["workspace_id"]
    user_id = env["user_id"]
    for src_idx in range(3):
        db.create_source(
            db_conn,
            workspace_id=ws_id,
            industry_pack="general",
            name=f"E2E Feed {src_idx}",
            domain=f"e2efeed{src_idx}.example.com",
            url=f"https://e2efeed{src_idx}.example.com",
            feed_url=f"https://e2efeed{src_idx}.example.com/rss.xml",
            fetch_mode="feed",
            tier=1,
            role="news",
            locales=["en-US"],
            topics=["erp", "operations"],
            enabled=True,
        )

    now = datetime.now(UTC)

    topics = [
        "Freight Dispatch Automation",
        "Zero-Based SaaS Budgeting",
        "Warehouse Barcode Telemetry",
        "Cross-Border Invoice Reconciliation",
        "Cold-Chain Sensor Calibration",
        "B2B Subscription Churn Forecasting",
        "Multi-Warehouse Inventory Allocation",
        "Vendor SLA Compliance Auditing",
        "Automated Customs Clearance Filing",
        "Field Technician Route Scheduling",
        "Procurement Lead-Time Variance",
        "Electronic Fiscal Receipt Archiving",
        "Dynamic Safety-Stock Thresholds",
        "Split-Shipment Carrier Negotiation",
        "Quarterly Working-Capital Benchmarking",
        "ERP Webhook Idempotency Patterns",
        "AP/AR Ledger Closing Checklists",
        "Real-Time Backorder Recovery Metrics",
    ]

    class MultiFeed18(FakeFeedSource):
        def fetch_feed(self, url: str, since: datetime | None = None) -> list[ResearchRecord]:
            if "e2efeed" not in url:
                return []
            host = url.split("//")[1].split("/")[0]
            feed_num = int(host.replace("e2efeed", "").split(".")[0])
            start = (feed_num * 6) % len(topics)
            return [
                ResearchRecord(
                    headline=topics[(start + idx) % len(topics)],
                    source=host,
                    url=f"https://{host}/post-{idx}",
                    published_at=now - timedelta(hours=idx + 1),
                    summary=f"Concise E2E summary #{idx} from {host}",
                )
                for idx in range(6)
            ]

    class EmptyNewsSearch:
        def healthcheck(self) -> None:
            return None

        def search(
            self,
            query: str,
            locale: str = "en-US",
            market: str = "US",
            since: Any = None,
            *,
            domain: str | None = None,
            **kwargs: Any,
        ) -> list[ResearchRecord]:
            return []

    with (
        patch("engine.integrations.fakes.FakeFeedSource", MultiFeed18),
        patch("engine.integrations.fakes.FakeNewsSearch", EmptyNewsSearch),
    ):
        run_res = services.run_week(
            db_conn,
            workspace_identifier=env["slug"],
            campaign_identifier=str(env["campaign_id"]),
            user_id=user_id,
            offline=True,
        )
    assert run_res["status"] == "completed"

    rep = services.report(db_conn, workspace_id=ws_id, run_id=run_res["id"])
    assert rep["target_themes_count"] == 15
    assert rep["research_depth"] == "shallow"
    assert rep["total_count"] == 15

    # Approve #1 with explicit per-theme deep research override
    winner_id = uuid.UUID(str(rep["items"][0]["id"]))
    decision = services.decide_topic(
        db_conn,
        workspace_id=ws_id,
        opportunity_id=winner_id,
        decision="approved",
        user_id=user_id,
        auto_brief=True,
        offline=True,
        research_depth="deep",
    )
    assert decision["status"] == "approved"
    assert decision["brief"]["research_depth"] == "deep"

    # Bulk reject the other 14 items
    bulk_res = services.bulk_reject_topics(
        db_conn,
        workspace_id=ws_id,
        run_id=run_res["id"],
        user_id=user_id,
        note="Out of sprint focus",
    )
    assert bulk_res["rejected_count"] == 14
