"""Tests for M12-02: lazy hydration, depth-parameterized briefing & dynamic cost estimation."""

from __future__ import annotations

import importlib
import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any
from unittest.mock import patch

import psycopg
import pytest

from engine import budget, db, research, services, strategy
from engine.contracts import ResearchRecord
from engine.integrations.fakes import FakeExtractor, FakeLLM, FakeNewsSearch
from engine.strategy.brief import _truncate_evidence_for_prompt

brief_mod = importlib.import_module("engine.strategy.brief")


def _seed_brief_env(
    conn: psycopg.Connection[Any],
    *,
    research_depth: str = "standard",
    extraction_status: str = "hydrated",
    opp_status: str = "approved",
    primary_url: str = "https://news.example.com/primary-story",
) -> dict[str, Any]:
    slug = f"ws-m12-02-{uuid.uuid4().hex[:8]}"
    ws_id = db.create_workspace(conn, slug=slug, name=f"M12-02 {slug}", industry_pack="general")
    owner = db.create_or_get_user(
        conn, email=f"m12-02-{uuid.uuid4().hex[:8]}@example.com", name="M12-02 Owner"
    )
    user_id = uuid.UUID(str(owner["user_id"]))
    db.create_membership(conn, workspace_id=ws_id, user_id=user_id, role="owner")
    db.save_brand_profile(
        conn,
        workspace_id=ws_id,
        schema_version=1,
        payload={
            "voice": "Practical editorial voice",
            "positioning": "Cloud B2B operations software",
            "capabilities": ["Workflow automation", "Real-time reporting"],
            "prohibited_claims": ["Zero errors guaranteed"],
            "prohibited_phrases": ["magic fix"],
            "cta_rules": ["Request an interactive demo"],
        },
        created_by=user_id,
    )
    camp_id = db.create_campaign(
        conn,
        workspace_id=ws_id,
        name="M12-02 Campaign",
        locale="en-US",
        market="US",
        articles_per_week=2,
        schedule_cron="0 9 * * 1",
        monthly_cap_usd=Decimal("300.00"),
        run_cap_usd=Decimal("50.00"),
        config={"candidate_themes_count": 10, "research_depth": research_depth},
        config_schema_version=1,
        created_by=user_id,
    )
    now = datetime.now(UTC)
    run_id = db.create_run(
        conn,
        workspace_id=ws_id,
        campaign_id=camp_id,
        trigger="manual",
        window_start=now - timedelta(days=7),
        window_end=now,
        run_cap_usd=Decimal("50.00"),
        code_version="engine-test",
        pack_version="pack-test",
        created_by=user_id,
    )
    src = db.create_source(
        conn,
        workspace_id=ws_id,
        industry_pack="general",
        name="Industry Wire",
        domain="news.example.com",
        url="https://news.example.com",
        feed_url="https://news.example.com/feed.xml",
        fetch_mode="feed",
        tier=1,
        role="news",
        locales=["en-US"],
        topics=["operations", "benchmarks"],
        enabled=True,
    )
    doc = db.upsert_document(
        conn,
        workspace_id=ws_id,
        source_id=src["id"],
        url=primary_url,
        canonical_url=primary_url,
        title="Mid-Market Operations Efficiency Benchmark 2026",
        published_at=now - timedelta(days=1),
        date_status="verified",
        fetch_status="ok",
        extracted_text="Verified snippet summary on workflow efficiency gains.",
        meta={
            "site_name": "Industry Wire",
            "source_role": "news",
            "summary": "Verified snippet summary on workflow efficiency gains.",
            "facts": ["38% faster close cycle across mid-market finance teams"],
            "extraction_status": extraction_status,
        },
    )
    rec = db.upsert_research_record(
        conn,
        workspace_id=ws_id,
        run_id=run_id,
        document_id=doc["id"],
        status="extracted",
        schema_version=1,
        payload={
            "schema_version": 1,
            "headline": "Mid-Market Operations Efficiency Benchmark 2026",
            "source": "Industry Wire",
            "url": primary_url,
            "canonical_url": primary_url,
            "published_at": (now - timedelta(days=1)).isoformat(),
            "summary": "Verified snippet summary on workflow efficiency gains.",
            "facts": ["38% faster close cycle across mid-market finance teams"],
            "source_type": "news",
            "verification_status": "verified",
            "extraction_status": extraction_status,
        },
    )
    opp = db.upsert_opportunity(
        conn,
        workspace_id=ws_id,
        run_id=run_id,
        record_id=rec["id"],
        scores={},
        total=Decimal("82.5"),
        funnel_stage="mofu",
        confidence="high",
        angle="Operational efficiency benchmarks for finance leaders",
        status="scored",
    )
    if opp_status == "approved":
        db.decide_opportunity(
            conn,
            workspace_id=ws_id,
            opportunity_id=opp["id"],
            decision="approved",
            user_id=user_id,
            decided_at=now,
        )
    return {
        "workspace_id": ws_id,
        "user_id": user_id,
        "campaign_id": camp_id,
        "run_id": run_id,
        "document_id": doc["id"],
        "record_id": rec["id"],
        "opportunity_id": opp["id"],
    }


def test_hydrate_primary_document_is_idempotent(
    db_conn: psycopg.Connection[Any],
) -> None:
    """Lazy hydration upgrades snippet_only document once and skips re-scrape when hydrated."""
    env = _seed_brief_env(db_conn, research_depth="shallow", extraction_status="snippet_only")
    now = datetime.now(UTC)

    class CountingExtractor(FakeExtractor):
        calls = 0

        def extract(self, url: str, html: str | None = None) -> ResearchRecord:
            self.calls += 1
            return ResearchRecord(
                headline="Full Extracted Efficiency Report 2026",
                source="Industry Wire",
                url=url,
                canonical_url=url,
                published_at=now - timedelta(days=1),
                summary="Full article extraction summary with detailed breakdown.",
                facts=["Extracted fact A: 42% adoption growth"],
                raw={
                    "fetch_status": "ok",
                    "http_status": 200,
                    "extracted_text": "Full extracted body text covering operations metrics.",
                },
            )

    class CountingLLM(FakeLLM):
        calls = 0

        def complete(self, prompt: str, schema: type[Any] | None = None) -> dict[str, Any]:
            self.calls += 1
            return super().complete(prompt, schema=schema)

    ext = CountingExtractor()
    llm_adapter = CountingLLM()

    first = research.hydrate_primary_document(
        db_conn,
        workspace_id=env["workspace_id"],
        document_id=env["document_id"],
        run_id=env["run_id"],
        extractor_adapter=ext,
        llm_adapter=llm_adapter,
    )
    assert first["hydrated"] is True
    assert first["hydration_fallback"] is False
    assert ext.calls == 1
    assert llm_adapter.calls == 1

    doc = db.get_document(db_conn, workspace_id=env["workspace_id"], document_id=env["document_id"])
    assert doc is not None
    assert (doc["meta"] or {}).get("extraction_status") == "hydrated"

    second = research.hydrate_primary_document(
        db_conn,
        workspace_id=env["workspace_id"],
        document_id=env["document_id"],
        run_id=env["run_id"],
        extractor_adapter=ext,
        llm_adapter=llm_adapter,
    )
    assert second["hydrated"] is False
    assert ext.calls == 1
    assert llm_adapter.calls == 1


@pytest.mark.parametrize("failure_mode", ["404", "paywalled", "timeout"])
def test_hydrate_primary_document_degrades_cleanly_on_failure(
    db_conn: psycopg.Connection[Any],
    failure_mode: str,
) -> None:
    """HTTP 404, paywall, or timeout degrades to verified snippet with hydration_fallback=True."""
    env = _seed_brief_env(
        db_conn,
        research_depth="shallow",
        extraction_status="snippet_only",
        primary_url=f"https://news.example.com/gated-{failure_mode}",
    )

    class FailingExtractor(FakeExtractor):
        def extract(self, url: str, html: str | None = None) -> ResearchRecord:
            if failure_mode == "timeout":
                raise TimeoutError("Origin timed out")
            status = "paywalled" if failure_mode == "paywalled" else "http_error"
            code = 403 if failure_mode == "paywalled" else 404
            return ResearchRecord(
                headline="Gated story",
                source="Industry Wire",
                url=url,
                summary="Gated fallback",
                raw={"fetch_status": status, "http_status": code},
            )

    res = research.hydrate_primary_document(
        db_conn,
        workspace_id=env["workspace_id"],
        document_id=env["document_id"],
        run_id=env["run_id"],
        extractor_adapter=FailingExtractor(),
        llm_adapter=FakeLLM(),
    )
    assert res["hydrated"] is False
    assert res["hydration_fallback"] is True
    assert res.get("warning")

    doc = db.get_document(db_conn, workspace_id=env["workspace_id"], document_id=env["document_id"])
    assert doc is not None
    assert doc["fetch_status"] == "ok"
    assert "Verified snippet summary" in str(doc.get("extracted_text") or "")
    assert (doc["meta"] or {}).get("hydration_fallback") is True


def _run_depth_sweep_case(
    db_conn: psycopg.Connection[Any],
    depth: str,
) -> dict[str, int]:
    now = datetime.now(UTC)
    env = _seed_brief_env(db_conn, research_depth=depth, extraction_status="hydrated")
    ws_id = env["workspace_id"]

    for s_idx in range(10):
        db.create_source(
            db_conn,
            workspace_id=ws_id,
            industry_pack="general",
            name=f"Data Src {s_idx}",
            domain=f"data{s_idx}.example.com",
            url=f"https://data{s_idx}.example.com",
            feed_url=None,
            fetch_mode="site_search",
            tier=1,
            role="data",
            locales=["en-US"],
            topics=["automation", "roi"],
            enabled=True,
        )

    # Pre-seed 28 evidence docs so limit cap (8 / 15 / 25) is directly observable
    data_src = db.list_sources(db_conn, workspace_id=ws_id, include_shared=False)[1]
    for d_idx in range(28):
        db.upsert_document(
            db_conn,
            workspace_id=ws_id,
            source_id=data_src["id"],
            url=f"https://data0.example.com/pre-{d_idx}",
            canonical_url=f"https://data0.example.com/pre-{d_idx}",
            title=f"Pre-seeded Benchmark Report #{d_idx}",
            published_at=now - timedelta(hours=d_idx + 1),
            date_status="verified",
            fetch_status="ok",
            extracted_text=f"Pre-seeded evidence text #{d_idx}",
            meta={"summary": f"Summary #{d_idx}", "facts": [f"Stat #{d_idx}"]},
        )

    class TrackingSearch(FakeNewsSearch):
        site_queries: int = 0
        open_queries: int = 0

        def search(
            self,
            query: str,
            locale: str,
            market: str,
            since: Any = None,
            *,
            domain: str | None = None,
            **kwargs: Any,
        ) -> list[ResearchRecord]:
            if query.startswith("site:"):
                self.site_queries += 1
                domain = query.split()[0].replace("site:", "")
            else:
                self.open_queries += 1
                domain = "openweb.example.com"
            return [
                ResearchRecord(
                    headline=f"Evidence Hit {idx} from {domain}",
                    source=domain,
                    url=f"https://{domain}/hit-{idx}",
                    published_at=now - timedelta(days=1),
                    summary=f"Hit summary {idx} for {domain}",
                    facts=[] if depth == "deep" else [f"Hit fact {idx}"],
                )
                for idx in range(5)
            ]

    class TrackingExtractor(FakeExtractor):
        extract_calls = 0

        def extract(self, url: str, html: str | None = None) -> ResearchRecord:
            self.extract_calls += 1
            return ResearchRecord(
                headline=f"Extracted {url}",
                source="data",
                url=url,
                canonical_url=url,
                published_at=now - timedelta(days=1),
                summary=f"Extracted summary for {url}",
                facts=[] if depth == "deep" else [f"Fact from {url}"],
                raw={"fetch_status": "ok", "extracted_text": f"Long text for {url}"},
            )

    class TrackingLLM(FakeLLM):
        research_calls = 0
        prompt_doc_count = 0

        def complete(self, prompt: str, schema: type[Any] | None = None) -> dict[str, Any]:
            if "extract_research" in prompt or "Content:\nLong text for" in prompt:
                self.research_calls += 1
            return super().complete(prompt, schema=schema)

    search_spy = TrackingSearch()
    ext_spy = TrackingExtractor()
    llm_spy = TrackingLLM()
    orig_prepare = brief_mod._prepare_brief_input

    def _capture_prepare(ctx: Any, spy: Any = llm_spy, orig: Any = orig_prepare) -> Any:
        spy.prompt_doc_count = len(ctx.evidence_documents)
        return orig(ctx)

    with patch.object(brief_mod, "_prepare_brief_input", side_effect=_capture_prepare):
        brief_row = strategy.brief(
            env["opportunity_id"],
            conn=db_conn,
            workspace_id=ws_id,
            actor_user_id=env["user_id"],
            offline=True,
            llm_adapter=llm_spy,
            news_search_adapter=search_spy,
            extractor_adapter=ext_spy,
        )

    assert brief_row["id"] is not None
    return {
        "site_queries": search_spy.site_queries,
        "open_queries": search_spy.open_queries,
        "extract_calls": ext_spy.extract_calls,
        "research_calls": llm_spy.research_calls,
        "prompt_doc_count": llm_spy.prompt_doc_count,
    }


def test_brief_evidence_sweep_scales_across_shallow_standard_deep(
    db_conn: psycopg.Connection[Any],
) -> None:
    """Evidence sweep fan-out, open-web queries, fact extract & doc caps scale monotonically."""
    results = {
        depth: _run_depth_sweep_case(db_conn, depth) for depth in ("shallow", "standard", "deep")
    }

    assert results["shallow"]["site_queries"] == 1
    assert results["shallow"]["extract_calls"] == 1
    assert results["shallow"]["open_queries"] == 0
    assert results["shallow"]["research_calls"] == 0
    assert results["shallow"]["prompt_doc_count"] <= 9

    assert results["standard"]["site_queries"] == 3
    assert results["standard"]["extract_calls"] == 6
    assert results["standard"]["open_queries"] == 0
    assert results["standard"]["research_calls"] == 0
    assert results["standard"]["prompt_doc_count"] <= 16

    assert results["deep"]["site_queries"] == 8
    assert results["deep"]["open_queries"] == 2
    assert results["deep"]["extract_calls"] == 8 * 4 + 2 * 4
    assert results["deep"]["research_calls"] > 0
    assert 16 <= results["deep"]["prompt_doc_count"] <= 26


def test_per_theme_depth_override_preserves_campaign_default(
    db_conn: psycopg.Connection[Any],
) -> None:
    """Approving/briefing a shallow discovery theme with research_depth='deep' keeps default."""
    env = _seed_brief_env(
        db_conn, research_depth="shallow", extraction_status="snippet_only", opp_status="scored"
    )
    ws_id = env["workspace_id"]
    now = datetime.now(UTC)

    for idx in range(5):
        db.create_source(
            db_conn,
            workspace_id=ws_id,
            industry_pack="general",
            name=f"Override Src {idx}",
            domain=f"ov{idx}.example.com",
            url=f"https://ov{idx}.example.com",
            feed_url=None,
            fetch_mode="site_search",
            tier=1,
            role="data",
            locales=["en-US"],
            topics=["erp"],
            enabled=True,
        )

    class SpySearch(FakeNewsSearch):
        calls = 0

        def search(
            self,
            query: str,
            locale: str,
            market: str,
            since: Any = None,
            *,
            domain: str | None = None,
            **kwargs: Any,
        ) -> list[ResearchRecord]:
            self.calls += 1
            return [
                ResearchRecord(
                    headline="Override Evidence",
                    source="ov",
                    url=f"https://ov.example.com/item-{self.calls}-{now.timestamp()}",
                    published_at=now - timedelta(days=1),
                    summary="Override hit",
                )
            ]

    res = services.decide_topic(
        db_conn,
        workspace_id=ws_id,
        opportunity_id=env["opportunity_id"],
        decision="approved",
        user_id=env["user_id"],
        auto_brief=True,
        offline=True,
        research_depth="deep",
    )
    assert res["status"] == "approved"
    assert res["brief"]["research_depth"] == "deep"

    # Lazy hydration upgraded primary document automatically
    doc = db.get_document(db_conn, workspace_id=ws_id, document_id=env["document_id"])
    assert doc is not None
    assert (doc["meta"] or {}).get("extraction_status") == "hydrated"

    # Parent campaign config remains 'shallow'
    camp = db.get_campaign(db_conn, workspace_id=ws_id, campaign_id=env["campaign_id"])
    assert camp is not None
    assert camp["config"]["research_depth"] == "shallow"


def test_deep_evidence_extraction_budget_guard_and_prompt_truncation(
    db_conn: psycopg.Connection[Any],
) -> None:
    """BudgetCapReached stops evidence extraction gracefully; prompt truncation keeps primary."""
    env = _seed_brief_env(db_conn, research_depth="deep", extraction_status="hydrated")
    ws_id = env["workspace_id"]
    run_id = env["run_id"]
    now = datetime.now(UTC)
    db.create_source(
        db_conn,
        workspace_id=ws_id,
        industry_pack="general",
        name="Budget Evidence Src",
        domain="budgetev.example.com",
        url="https://budgetev.example.com",
        feed_url=None,
        fetch_mode="site_search",
        tier=1,
        role="data",
        locales=["en-US"],
        topics=["finance"],
        enabled=True,
    )

    class CapSearch(FakeNewsSearch):
        def search(
            self,
            query: str,
            locale: str,
            market: str,
            since: Any = None,
            *,
            domain: str | None = None,
            **kwargs: Any,
        ) -> list[ResearchRecord]:
            return [
                ResearchRecord(
                    headline="Budget Ev Story",
                    source="budgetev",
                    url=f"https://budgetev.example.com/item-{uuid.uuid4().hex[:6]}",
                    published_at=now - timedelta(days=1),
                    summary="Summary",
                )
            ]

    class RawExtractor(FakeExtractor):
        def extract(self, url: str, html: str | None = None) -> ResearchRecord:
            return ResearchRecord(
                headline="Extracted Ev",
                source="budgetev",
                url=url,
                canonical_url=url,
                published_at=now - timedelta(days=1),
                summary="Summary",
                facts=[],
                raw={"fetch_status": "ok", "extracted_text": "Detailed report " * 20},
            )

    with patch.object(
        budget,
        "check_run_budget",
        side_effect=budget.BudgetCapReached(run_id, Decimal("50.00"), Decimal("51.00")),
    ):
        brief_row = strategy.brief(
            env["opportunity_id"],
            conn=db_conn,
            workspace_id=ws_id,
            actor_user_id=env["user_id"],
            offline=True,
            news_search_adapter=CapSearch(),
            extractor_adapter=RawExtractor(),
            llm_adapter=FakeLLM(),
        )
    assert brief_row["id"] is not None
    assert brief_row["evidence_cap_reached"] is True

    # Prompt truncation keeps primary document and enforces char budget
    primary_id = str(env["document_id"])
    many_docs = [
        {
            "id": str(uuid.uuid4()),
            "title": f"Evidence {i}",
            "summary": "X" * 800,
            "facts": ["F" * 300],
        }
        for i in range(25)
    ]
    many_docs.append(
        {"id": primary_id, "title": "Primary Doc", "summary": "Primary text", "facts": ["P1"]}
    )
    capped = _truncate_evidence_for_prompt(many_docs, primary_id=primary_id, max_total_chars=4000)
    assert any(d["id"] == primary_id for d in capped)
    assert len(capped) < len(many_docs)


def test_estimate_monthly_cost_backward_compat_and_monotonicity() -> None:
    """Default estimate preserves v0.3.0 formula and scales monotonically across depth/breadth."""
    assert services.estimate_monthly_cost(4) == Decimal("34.00")
    low = services.estimate_monthly_cost(4, candidate_themes_count=5, research_depth="shallow")
    mid = services.estimate_monthly_cost(4, candidate_themes_count=10, research_depth="standard")
    high = services.estimate_monthly_cost(4, candidate_themes_count=30, research_depth="deep")
    assert low < mid < high


def test_bulk_reject_topics_auth_and_atomic_rejection(
    db_conn: psycopg.Connection[Any],
) -> None:
    """bulk_reject_topics enforces campaign-creator auth and rejects only eligible scored items."""
    env = _seed_brief_env(db_conn, opp_status="scored")
    ws_id = env["workspace_id"]
    run_id = env["run_id"]
    now = datetime.now(UTC)

    other_user = db.create_or_get_user(
        conn=db_conn, email=f"other-{uuid.uuid4().hex[:6]}@example.com", name="Other Member"
    )
    other_id = uuid.UUID(str(other_user["user_id"]))
    db.create_membership(db_conn, workspace_id=ws_id, user_id=other_id, role="owner")

    with pytest.raises(PermissionError):
        services.bulk_reject_topics(
            db_conn,
            workspace_id=ws_id,
            run_id=run_id,
            user_id=other_id,
            note="Not allowed",
        )

    doc2 = db.upsert_document(
        db_conn,
        workspace_id=ws_id,
        url="https://news.example.com/second-topic",
        canonical_url="https://news.example.com/second-topic",
        title="Second Scored Topic",
        date_status="verified",
        published_at=now - timedelta(hours=2),
        fetch_status="ok",
    )
    rec2 = db.upsert_research_record(
        db_conn,
        workspace_id=ws_id,
        run_id=run_id,
        document_id=doc2["id"],
        status="extracted",
        schema_version=1,
        payload={"headline": "Second Scored Topic"},
    )
    db.upsert_opportunity(
        db_conn,
        workspace_id=ws_id,
        run_id=run_id,
        record_id=rec2["id"],
        scores={},
        total=Decimal("71.0"),
        funnel_stage="tofu",
        confidence="medium",
        angle="Second angle",
        status="scored",
    )

    out = services.bulk_reject_topics(
        db_conn,
        workspace_id=ws_id,
        run_id=run_id,
        user_id=env["user_id"],
        note="Bulk pruned",
    )
    assert out["rejected_count"] == 2
    remaining = db.list_opportunities(db_conn, workspace_id=ws_id, run_id=run_id)
    assert all(item["status"] == "rejected" for item in remaining)
