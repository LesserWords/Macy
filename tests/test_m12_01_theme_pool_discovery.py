"""Tests for M12-01: theme pool (5-30), depth profiles, bounded discovery & partial cap."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any
from unittest.mock import patch

import psycopg
import pytest
from hypothesis import given
from hypothesis import strategies as st
from pydantic import ValidationError

from engine import budget, db, pipeline, research, services
from engine.contracts import (
    RESEARCH_DEPTH_PROFILES,
    CampaignConfig,
    KeywordData,
    ResearchDepthProfile,
    ResearchRecord,
    compute_max_per_source,
    resolve_research_profile,
)
from engine.integrations.fakes import FakeExtractor, FakeFeedSource, FakeLLM, FakeNewsSearch
from engine.strategy import score


def _seed_workspace_campaign_owner(
    conn: psycopg.Connection[Any],
    *,
    config: dict[str, Any] | None = None,
    run_cap_usd: Decimal = Decimal("50.00"),
    monthly_cap_usd: Decimal = Decimal("300.00"),
) -> tuple[uuid.UUID, uuid.UUID, uuid.UUID]:
    slug = f"ws-m12-{uuid.uuid4().hex[:8]}"
    ws_id = db.create_workspace(
        conn,
        name=f"M12 Workspace {slug}",
        slug=slug,
        industry_pack="general",
    )
    owner = db.create_or_get_user(
        conn,
        email=f"m12-owner-{uuid.uuid4().hex[:8]}@example.com",
        name="M12 Owner",
    )
    user_id = uuid.UUID(str(owner["user_id"]))
    db.create_membership(conn, workspace_id=ws_id, user_id=user_id, role="owner")
    db.save_brand_profile(
        conn,
        workspace_id=ws_id,
        schema_version=1,
        payload={
            "voice": "Direct, practical, analytical B2B voice",
            "positioning": "Cloud ERP software for growing mid-market operations",
            "capabilities": ["Automated billing", "Inventory sync", "Tax compliance"],
            "prohibited_claims": ["Guaranteed 100% uptime"],
            "prohibited_phrases": ["magic solution"],
            "cta_rules": ["Book a guided product walkthrough"],
        },
        created_by=user_id,
    )
    camp_id = db.create_campaign(
        conn,
        workspace_id=ws_id,
        name="M12 Editorial Campaign",
        locale="en-US",
        market="US",
        articles_per_week=2,
        schedule_cron="0 9 * * 1",
        monthly_cap_usd=monthly_cap_usd,
        run_cap_usd=run_cap_usd,
        config=config if config is not None else {},
        config_schema_version=1,
        created_by=user_id,
    )
    return ws_id, user_id, camp_id


_DISTINCT_WORDS = [
    "alpha billing automation",
    "beta inventory ledger",
    "gamma warehouse routing",
    "delta payroll compliance",
    "epsilon supplier portal",
    "zeta customs clearance",
    "eta freight reconciliation",
    "theta treasury forecasting",
    "iota invoice factoring",
    "kappa vendor onboarding",
    "lambda procurement audit",
    "mu contract renewals",
    "nu subscription churn",
    "xi demand planning",
    "omicron quota attainment",
    "pi ledger consolidation",
    "rho expense controls",
    "sigma tax withholding",
    "tau fleet maintenance",
    "upsilon margin analytics",
    "phi channel partners",
    "chi cold-chain telemetry",
    "psi working capital",
    "omega ecommerce returns",
    "aurora field service",
    "boreal order fulfillment",
    "cobalt credit scoring",
    "draco batch settlement",
    "ember retail POS",
    "fjord customs tariff",
]


def _topic_title(idx: int) -> str:
    return f"{_DISTINCT_WORDS[idx % len(_DISTINCT_WORDS)].title()} Report {uuid.uuid4().hex[:6]}"


def _create_feed_source(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    name: str,
    domain: str,
) -> dict[str, Any]:
    return db.create_source(
        conn,
        workspace_id=workspace_id,
        industry_pack="general",
        name=name,
        domain=domain,
        url=f"https://{domain}",
        feed_url=f"https://{domain}/feed.xml",
        fetch_mode="feed",
        tier=1,
        role="news",
        locales=["en-US"],
        topics=["saas", "erp"],
        enabled=True,
    )


def _make_run(  # noqa: PLR0913
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    campaign_id: uuid.UUID,
    user_id: uuid.UUID,
    window_days: int = 7,
    run_cap_usd: Decimal = Decimal("50.00"),
) -> uuid.UUID:
    now = datetime.now(UTC)
    return db.create_run(
        conn,
        workspace_id=workspace_id,
        campaign_id=campaign_id,
        trigger="manual",
        window_start=now - timedelta(days=window_days),
        window_end=now,
        run_cap_usd=run_cap_usd,
        code_version="engine-test",
        pack_version="pack-test",
        created_by=user_id,
    )


def test_campaign_config_theme_pool_and_depth_validation() -> None:
    """CampaignConfig enforces 5..30 bounds, depth choices, and backward-compatible defaults."""
    legacy = CampaignConfig.model_validate({"goal": "authority"})
    assert legacy.candidate_themes_count == 10
    assert legacy.research_depth == "standard"
    assert legacy.auto_widen_window is True
    assert legacy.max_per_source is None

    low = CampaignConfig(candidate_themes_count=5, research_depth="shallow", max_per_source=2)
    high = CampaignConfig(
        candidate_themes_count=30,
        research_depth="deep",
        auto_widen_window=False,
        max_per_source=10,
    )
    assert low.candidate_themes_count == 5
    assert high.candidate_themes_count == 30

    with pytest.raises(ValidationError):
        CampaignConfig(candidate_themes_count=4)
    with pytest.raises(ValidationError):
        CampaignConfig(candidate_themes_count=31)
    with pytest.raises(ValidationError):
        CampaignConfig.model_validate({"research_depth": "ultra"})


@given(
    n=st.integers(min_value=5, max_value=30),
    active_sources=st.integers(min_value=1, max_value=12),
)
def test_hypothesis_depth_profiles_monotonic_and_fair_share(
    n: int,
    active_sources: int,
) -> None:
    """ResearchDepthProfile caps are strictly monotonic shallow <= standard <= deep."""
    shallow = resolve_research_profile("shallow")
    standard = resolve_research_profile("standard")
    deep = resolve_research_profile("deep")
    assert isinstance(shallow, ResearchDepthProfile)
    assert set(RESEARCH_DEPTH_PROFILES.keys()) == {"shallow", "standard", "deep"}

    assert shallow.raw_pool_cap(n) <= standard.raw_pool_cap(n) <= deep.raw_pool_cap(n)
    assert (
        shallow.evidence_max_sources <= standard.evidence_max_sources <= deep.evidence_max_sources
    )
    assert (
        shallow.evidence_hits_per_source
        <= standard.evidence_hits_per_source
        <= deep.evidence_hits_per_source
    )
    assert shallow.evidence_doc_limit <= standard.evidence_doc_limit <= deep.evidence_doc_limit
    assert shallow.open_web_queries <= standard.open_web_queries <= deep.open_web_queries
    assert shallow.discovery_extract_mode == "snippet_only"
    assert standard.discovery_extract_mode == "full"
    assert deep.pre_score_seo_volume is True

    fair_cap = compute_max_per_source(n, active_sources)
    assert 2 <= fair_cap <= n
    assert compute_max_per_source(n, active_sources, explicit_max=3) == 3


def test_shallow_discovery_skips_full_scrape_and_llm_extract(
    db_conn: psycopg.Connection[Any],
) -> None:
    """Shallow discovery stores verified snippet_only records with zero full-scrape or LLM calls."""
    ws_id, user_id, camp_id = _seed_workspace_campaign_owner(
        db_conn,
        config={"candidate_themes_count": 6, "research_depth": "shallow"},
    )
    _create_feed_source(db_conn, workspace_id=ws_id, name="SaaS Weekly", domain="saasweekly.test")
    run_id = _make_run(db_conn, workspace_id=ws_id, campaign_id=camp_id, user_id=user_id)
    run_row = db.get_run(db_conn, workspace_id=ws_id, run_id=run_id)
    assert run_row is not None

    now = datetime.now(UTC)

    class CountingExtractor(FakeExtractor):
        calls = 0

        def extract(self, url: str, html: str | None = None) -> ResearchRecord:
            self.calls += 1
            return super().extract(url, html=html)

    class CountingLLM(FakeLLM):
        calls = 0

        def complete(self, prompt: str, schema: type[Any] | None = None) -> dict[str, Any]:
            self.calls += 1
            return super().complete(prompt, schema=schema)

    class MultiFeed(FakeFeedSource):
        def fetch_feed(self, url: str, since: datetime | None = None) -> list[ResearchRecord]:
            return [
                ResearchRecord(
                    headline=_topic_title(idx),
                    source="SaaS Weekly",
                    url=f"https://saasweekly.test/post-{idx}",
                    published_at=now - timedelta(hours=idx + 1),
                    summary=f"Concise snippet summary for topic {idx}.",
                    facts=[f"Fact #{idx} from RSS snippet"],
                )
                for idx in range(6)
            ]

    ext = CountingExtractor()
    llm_mock = CountingLLM()
    records = research.collect(
        db_conn,
        run_row,
        feed_adapter=MultiFeed(),
        news_search_adapter=FakeNewsSearch(),
        extractor_adapter=ext,
        llm_adapter=llm_mock,
        include_shared=False,
    )

    assert len(records) == 6
    assert ext.calls == 0
    assert llm_mock.calls == 0
    for rec in records:
        assert rec["status"] == "extracted"
        assert rec["payload"]["extraction_status"] == "snippet_only"
        doc = db.get_document(
            db_conn, workspace_id=ws_id, document_id=uuid.UUID(str(rec["document_id"]))
        )
        assert doc is not None
        assert doc["fetch_status"] == "ok"
        assert (doc["meta"] or {}).get("extraction_status") == "snippet_only"


def test_round_robin_fair_sampling_prevents_single_feed_monopoly(
    db_conn: psycopg.Connection[Any],
) -> None:
    """One noisy feed with 40 items does not crowd out 3 quieter feeds for a 12-theme pool."""
    ws_id, user_id, camp_id = _seed_workspace_campaign_owner(
        db_conn,
        config={"candidate_themes_count": 12, "research_depth": "shallow"},
    )
    _create_feed_source(db_conn, workspace_id=ws_id, name="Noisy Wire", domain="noisy.test")
    _create_feed_source(db_conn, workspace_id=ws_id, name="FinOps Journal", domain="finops.test")
    _create_feed_source(db_conn, workspace_id=ws_id, name="Supply Digest", domain="supply.test")
    _create_feed_source(db_conn, workspace_id=ws_id, name="Tax Monitor", domain="taxmon.test")
    run_id = _make_run(db_conn, workspace_id=ws_id, campaign_id=camp_id, user_id=user_id)
    run_row = db.get_run(db_conn, workspace_id=ws_id, run_id=run_id)
    assert run_row is not None

    now = datetime.now(UTC)

    class SkewedFeed(FakeFeedSource):
        def fetch_feed(self, url: str, since: datetime | None = None) -> list[ResearchRecord]:
            count = 40 if "noisy.test" in url else 5
            prefix = url.split("//")[1].split(".")[0]
            return [
                ResearchRecord(
                    headline=f"{prefix.title()} {_topic_title(idx)}",
                    source=prefix,
                    url=f"https://{prefix}.test/article-{idx}",
                    published_at=now - timedelta(hours=idx + 1),
                    summary=f"Summary {idx} from {prefix}",
                )
                for idx in range(count)
            ]

    records = research.collect(
        db_conn,
        run_row,
        feed_adapter=SkewedFeed(),
        news_search_adapter=FakeNewsSearch(),
        extractor_adapter=FakeExtractor(),
        llm_adapter=FakeLLM(),
        include_shared=False,
    )

    profile = resolve_research_profile("shallow")
    assert len(records) <= profile.raw_pool_cap(12)
    domains_represented = {
        str(rec["payload"].get("url") or "").split("//")[1].split("/")[0] for rec in records
    }
    assert {"noisy.test", "finops.test", "supply.test", "taxmon.test"} <= domains_represented


def test_thin_feed_auto_widens_window_and_respects_opt_out(
    db_conn: psycopg.Connection[Any],
) -> None:
    """Thin feeds auto-widen 7d -> 14d -> 30d without inventing items, or stop when opted out."""
    now = datetime.now(UTC)

    class WindowedFeed(FakeFeedSource):
        def fetch_feed(self, url: str, since: datetime | None = None) -> list[ResearchRecord]:
            assert since is not None
            days_back = round((now - since).total_seconds() / 86400)
            total = 3 if days_back <= 8 else (8 if days_back <= 16 else 15)
            return [
                ResearchRecord(
                    headline=_topic_title(idx),
                    source="Windowed Feed",
                    url=f"https://windowed.test/news-{idx}",
                    published_at=now - timedelta(days=min(idx + 1, 25)),
                    summary=f"Grounded news item #{idx}",
                )
                for idx in range(total)
            ]

    # Case 1: auto_widen_window=True -> widens to 30d and gets 15 items
    ws1, u1, c1 = _seed_workspace_campaign_owner(
        db_conn,
        config={
            "candidate_themes_count": 15,
            "research_depth": "shallow",
            "auto_widen_window": True,
        },
    )
    _create_feed_source(db_conn, workspace_id=ws1, name="Windowed", domain="windowed.test")
    r1 = _make_run(db_conn, workspace_id=ws1, campaign_id=c1, user_id=u1, window_days=7)
    row1 = db.get_run(db_conn, workspace_id=ws1, run_id=r1)
    assert row1 is not None

    recs1 = research.collect(
        db_conn,
        row1,
        feed_adapter=WindowedFeed(),
        news_search_adapter=FakeNewsSearch(),
        extractor_adapter=FakeExtractor(),
        llm_adapter=FakeLLM(),
        include_shared=False,
    )
    assert len(recs1) == 15
    summary1 = db.get_latest_run_event_payload(
        db_conn, workspace_id=ws1, run_id=r1, event_type="run.discovery_summary"
    )
    assert summary1 is not None
    assert summary1["effective_window_days"] == 30
    assert summary1["auto_widened"] is True

    # Case 2: auto_widen_window=False -> stays at 7d (3 real items, zero fabrication)
    ws2, u2, c2 = _seed_workspace_campaign_owner(
        db_conn,
        config={
            "candidate_themes_count": 15,
            "research_depth": "shallow",
            "auto_widen_window": False,
        },
    )
    _create_feed_source(db_conn, workspace_id=ws2, name="Windowed2", domain="windowed.test")
    r2 = _make_run(db_conn, workspace_id=ws2, campaign_id=c2, user_id=u2, window_days=7)
    row2 = db.get_run(db_conn, workspace_id=ws2, run_id=r2)
    assert row2 is not None

    recs2 = research.collect(
        db_conn,
        row2,
        feed_adapter=WindowedFeed(),
        news_search_adapter=FakeNewsSearch(),
        extractor_adapter=FakeExtractor(),
        llm_adapter=FakeLLM(),
        include_shared=False,
    )
    assert len(recs2) == 3
    summary2 = db.get_latest_run_event_payload(
        db_conn, workspace_id=ws2, run_id=r2, event_type="run.discovery_summary"
    )
    assert summary2 is not None
    assert summary2["effective_window_days"] == 7
    assert summary2["auto_widened"] is False


def test_prescore_filtering_and_dynamic_report_limit_up_to_30(
    db_conn: psycopg.Connection[Any],
) -> None:
    """Pre-score filter skips covered/rejected items before scoring; report respects limit<=30."""
    ws_id, user_id, camp_id = _seed_workspace_campaign_owner(
        db_conn,
        config={"candidate_themes_count": 22, "research_depth": "shallow"},
    )
    now = datetime.now(UTC)

    # Seed published sitemap entry matching one story
    db.create_publication(
        db_conn,
        workspace_id=ws_id,
        url="https://blog.example.com/posts/cloud-tax-automation-2026",
        title="Cloud Tax Automation Compliance Guide 2026",
        published_at=now - timedelta(days=5),
    )

    # Seed a prior rejected opportunity matching another story title
    prior_run = _make_run(db_conn, workspace_id=ws_id, campaign_id=camp_id, user_id=user_id)
    prior_doc = db.upsert_document(
        db_conn,
        workspace_id=ws_id,
        url="https://news.example.com/old-rejected-theme",
        canonical_url="https://news.example.com/old-rejected-theme",
        title="Deprecated Legacy Spreadsheet Tips",
        date_status="verified",
        published_at=now - timedelta(days=3),
        fetch_status="ok",
    )
    prior_rec = db.upsert_research_record(
        db_conn,
        workspace_id=ws_id,
        run_id=prior_run,
        document_id=prior_doc["id"],
        status="extracted",
        schema_version=1,
        payload={"headline": "Deprecated Legacy Spreadsheet Tips", "summary": "Old summary"},
    )
    prior_opp = db.upsert_opportunity(
        conn=db_conn,
        workspace_id=ws_id,
        run_id=prior_run,
        record_id=prior_rec["id"],
        scores={},
        total=Decimal("55.0"),
        funnel_stage="tofu",
        confidence="medium",
        angle="Old angle",
        status="scored",
    )
    db.decide_opportunity(
        db_conn,
        workspace_id=ws_id,
        opportunity_id=prior_opp["id"],
        decision="rejected",
        user_id=user_id,
        decided_at=now - timedelta(days=2),
    )
    db.update_run_status(
        db_conn,
        workspace_id=ws_id,
        run_id=prior_run,
        expected_status=None,
        new_status="completed",
    )

    # Create target run with 22 fresh records + 2 filtered records (1 covered, 1 rejected)
    run_id = _make_run(db_conn, workspace_id=ws_id, campaign_id=camp_id, user_id=user_id)
    run_row = db.get_run(db_conn, workspace_id=ws_id, run_id=run_id)
    assert run_row is not None

    titles = [
        "Cloud Tax Automation Compliance Guide 2026",
        "Deprecated Legacy Spreadsheet Tips",
        *[_topic_title(idx) for idx in range(22)],
    ]
    for idx, title in enumerate(titles):
        doc = db.upsert_document(
            db_conn,
            workspace_id=ws_id,
            url=f"https://feed.test/story-{idx}",
            canonical_url=f"https://feed.test/story-{idx}",
            title=title,
            date_status="verified",
            published_at=now - timedelta(hours=idx + 1),
            fetch_status="ok",
            extracted_text=f"Snippet for {title}",
            meta={"extraction_status": "snippet_only"},
        )
        db.upsert_research_record(
            db_conn,
            workspace_id=ws_id,
            run_id=run_id,
            document_id=doc["id"],
            status="extracted",
            schema_version=1,
            payload={
                "headline": title,
                "url": f"https://feed.test/story-{idx}",
                "summary": f"Summary {idx}",
                "extraction_status": "snippet_only",
            },
        )

    class CountingScoreLLM(FakeLLM):
        score_calls = 0

        def complete(
            self,
            prompt: str,
            schema: type[Any] | None = None,
            **kwargs: Any,
        ) -> dict[str, Any]:
            self.score_calls += 1
            return super().complete(prompt, schema=schema)

    llm_adapter = CountingScoreLLM()
    ranked = score.score_run(db_conn, run_row, llm_adapter=llm_adapter)
    assert llm_adapter.score_calls == 22
    assert len(ranked) == 22

    report_out = services.report(db_conn, workspace_id=ws_id, run_id=run_id)
    assert report_out["total_count"] == 22
    assert report_out["target_themes_count"] == 22
    assert len(report_out["items"]) == 22


def test_partial_shortlist_preserved_when_budget_cap_reached_mid_scoring(
    db_conn: psycopg.Connection[Any],
) -> None:
    """BudgetCapReached mid-scoring preserves scored items and surfaces partial Gate 1 report."""
    ws_id, user_id, camp_id = _seed_workspace_campaign_owner(
        db_conn,
        config={"candidate_themes_count": 12, "research_depth": "shallow"},
    )
    _create_feed_source(db_conn, workspace_id=ws_id, name="Cap Feed", domain="capfeed.test")
    run_id = _make_run(db_conn, workspace_id=ws_id, campaign_id=camp_id, user_id=user_id)
    now = datetime.now(UTC)

    class TwelveItemsFeed(FakeFeedSource):
        def fetch_feed(self, url: str, since: datetime | None = None) -> list[ResearchRecord]:
            return [
                ResearchRecord(
                    headline=_topic_title(idx),
                    source="Cap Feed",
                    url=f"https://capfeed.test/item-{idx}",
                    published_at=now - timedelta(hours=idx + 1),
                    summary=f"Summary {idx}",
                )
                for idx in range(12)
            ]

    call_counter = {"count": 0}
    orig_score_record = score.score_record

    def _capping_score_record(*args: Any, **kwargs: Any) -> Any:
        call_counter["count"] += 1
        if call_counter["count"] == 6:
            raise budget.BudgetCapReached(
                run_id=run_id,
                run_cap_usd=Decimal("50.00"),
                projected_cost=Decimal("51.00"),
            )
        return orig_score_record(*args, **kwargs)

    with patch.object(score, "score_record", side_effect=_capping_score_record):
        finished = pipeline.execute_run(
            db_conn,
            run_id,
            workspace_id=ws_id,
            offline=True,
            feed_adapter=TwelveItemsFeed(),
            news_search_adapter=FakeNewsSearch(),
            extractor_adapter=FakeExtractor(),
            llm_adapter=FakeLLM(),
        )

    assert finished["status"] == "completed"
    rep = services.report(db_conn, workspace_id=ws_id, run_id=run_id)
    assert rep["total_count"] == 5
    assert rep["partial_shortlist"] is True


def test_deep_prescore_seo_enrichment_and_fallback(
    db_conn: psycopg.Connection[Any],
) -> None:
    """Deep scoring calls keyword_provider pre-score and falls back cleanly on errors."""
    ws_id, user_id, camp_id = _seed_workspace_campaign_owner(
        db_conn,
        config={"candidate_themes_count": 5, "research_depth": "deep"},
    )
    now = datetime.now(UTC)
    run_id = _make_run(db_conn, workspace_id=ws_id, campaign_id=camp_id, user_id=user_id)
    run_row = db.get_run(db_conn, workspace_id=ws_id, run_id=run_id)
    assert run_row is not None

    for idx in range(2):
        doc = db.upsert_document(
            db_conn,
            workspace_id=ws_id,
            url=f"https://deep.test/story-{idx}",
            canonical_url=f"https://deep.test/story-{idx}",
            title=f"Inventory Automation Trend {idx}",
            date_status="verified",
            published_at=now - timedelta(hours=idx + 1),
            fetch_status="ok",
            extracted_text=f"Detailed content {idx}",
        )
        db.upsert_research_record(
            db_conn,
            workspace_id=ws_id,
            run_id=run_id,
            document_id=doc["id"],
            status="extracted",
            schema_version=1,
            payload={"headline": f"Inventory Automation Trend {idx}", "summary": f"Summary {idx}"},
        )

    class StubKeywordProvider:
        calls = 0

        def healthcheck(self) -> None:
            return None

        def lookup(
            self, terms: list[str], locale: str, market: str, **kwargs: Any
        ) -> list[KeywordData]:
            self.calls += 1
            return [
                KeywordData(keyword=terms[0], search_volume=1400, difficulty=32.0, intent="info")
            ]

    kw_provider = StubKeywordProvider()
    opps = score.score_run(db_conn, run_row, llm_adapter=FakeLLM(), keyword_provider=kw_provider)
    assert kw_provider.calls >= 1
    assert opps[0]["scores"]["trend"]["is_estimate"] is False

    db.update_run_status(
        db_conn,
        workspace_id=ws_id,
        run_id=run_id,
        expected_status=None,
        new_status="completed",
    )

    # Fallback when provider raises
    run_id_2 = _make_run(db_conn, workspace_id=ws_id, campaign_id=camp_id, user_id=user_id)
    run_row_2 = db.get_run(db_conn, workspace_id=ws_id, run_id=run_id_2)
    assert run_row_2 is not None
    doc2 = db.upsert_document(
        db_conn,
        workspace_id=ws_id,
        url="https://deep.test/story-err",
        canonical_url="https://deep.test/story-err",
        title="Supply Chain Visibility Metric",
        date_status="verified",
        published_at=now - timedelta(hours=1),
        fetch_status="ok",
        extracted_text="Text",
    )
    db.upsert_research_record(
        db_conn,
        workspace_id=ws_id,
        run_id=run_id_2,
        document_id=doc2["id"],
        status="extracted",
        schema_version=1,
        payload={"headline": "Supply Chain Visibility Metric", "summary": "Summary"},
    )

    class BrokenKeywordProvider:
        def healthcheck(self) -> None:
            return None

        def lookup(
            self, terms: list[str], locale: str, market: str, **kwargs: Any
        ) -> list[KeywordData]:
            raise RuntimeError("SEO upstream timeout")

    opps_err = score.score_run(
        db_conn, run_row_2, llm_adapter=FakeLLM(), keyword_provider=BrokenKeywordProvider()
    )
    assert opps_err[0]["scores"]["trend"]["is_estimate"] is True


def test_tenant_isolation_for_run_snapshots_and_rejected_match(
    db_conn: psycopg.Connection[Any],
) -> None:
    """New M12 DB helpers strictly enforce workspace_id scoping."""
    ws_a, u_a, c_a = _seed_workspace_campaign_owner(db_conn)
    ws_b, _u_b, _c_b = _seed_workspace_campaign_owner(db_conn)
    run_a = _make_run(db_conn, workspace_id=ws_a, campaign_id=c_a, user_id=u_a)

    db.insert_event(
        db_conn,
        workspace_id=ws_a,
        event_type="run.config_snapshot",
        entity_type="run",
        entity_id=run_a,
        payload={"candidate_themes_count": 25, "research_depth": "shallow"},
        actor_user_id=u_a,
    )
    assert (
        db.get_latest_run_event_payload(
            db_conn, workspace_id=ws_a, run_id=run_a, event_type="run.config_snapshot"
        )
        is not None
    )
    assert (
        db.get_latest_run_event_payload(
            db_conn, workspace_id=ws_b, run_id=run_a, event_type="run.config_snapshot"
        )
        is None
    )
    assert (
        db.find_rejected_story_match(
            db_conn, workspace_id=ws_b, title="Anything", canonical_url="https://example.test/x"
        )
        is False
    )
