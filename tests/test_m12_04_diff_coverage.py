"""M12 diff-coverage: error branches and guards for theme pool + research depth (ADR-035)."""

from __future__ import annotations

import argparse
import importlib
import uuid
from decimal import Decimal
from types import SimpleNamespace
from typing import Any
from unittest.mock import MagicMock, patch

import psycopg
import pytest

from engine import cli, db, pipeline, research, services
from engine.contracts import resolve_research_profile
from engine.integrations.fakes import FakeFeedSource
from engine.integrations.registry import IntegrationMissing
from engine.strategy import score
from tests.m12_helpers import create_m12_workspace_owner_and_brand

brief_mod = importlib.import_module("engine.strategy.brief")


class _RaisingSearch:
    def search(self, query: str, **kwargs: Any) -> list[Any]:
        raise RuntimeError("search upstream down")


class _HitsSearch:
    def search(self, query: str, **kwargs: Any) -> list[Any]:
        return [SimpleNamespace(url="https://evidence.test/a")]


class _KeywordStub:
    def lookup(self, terms: list[str], **kwargs: Any) -> list[Any]:
        return []


def test_parse_theme_pool_count_rejects_non_integer() -> None:
    with pytest.raises(argparse.ArgumentTypeError, match="Expected integer"):
        cli._parse_theme_pool_count("many")
    with pytest.raises(argparse.ArgumentTypeError, match="between 5 and 30"):
        cli._parse_theme_pool_count("31")
    assert cli._parse_theme_pool_count("12") == 12


def test_resolve_research_profile_rejects_unknown_depth() -> None:
    with pytest.raises(ValueError, match="Invalid research_depth"):
        resolve_research_profile("ultra")


def test_pipeline_keyword_provider_missing_integration_returns_none() -> None:
    with (
        patch.object(pipeline, "_is_live_mode", return_value=True),
        patch.object(pipeline, "plugin_config", side_effect=IntegrationMissing("keyword")),
    ):
        result = pipeline._resolve_optional_keyword_provider(
            MagicMock(), ws_id=uuid.uuid4(), run_id=uuid.uuid4(), offline=False
        )
    assert result is None

    sentinel = object()
    with (
        patch.object(pipeline, "_is_live_mode", return_value=True),
        patch.object(pipeline, "plugin_config", return_value=(MagicMock(), MagicMock())),
        patch.object(pipeline, "_instantiate_plugin", return_value=sentinel),
    ):
        built = pipeline._resolve_optional_keyword_provider(
            MagicMock(), ws_id=uuid.uuid4(), run_id=uuid.uuid4(), offline=False
        )
    assert built is sentinel


def test_hydration_llm_failure_keeps_snippet_and_missing_doc_is_noop() -> None:
    with patch.object(research, "_run_llm_research_extraction", side_effect=RuntimeError("boom")):
        research._enrich_hydrated_doc_with_llm(
            MagicMock(),
            workspace_id=uuid.uuid4(),
            document_id=uuid.uuid4(),
            run_id=uuid.uuid4(),
            updated_doc={"meta": {}},
            llm_adapter=None,
        )

    with patch.object(db, "get_document", return_value=None):
        missing = research.hydrate_primary_document(
            MagicMock(),
            workspace_id=uuid.uuid4(),
            document_id=uuid.uuid4(),
            run_id=uuid.uuid4(),
            extractor_adapter=MagicMock(),
        )
    assert missing == {"hydrated": False, "hydration_fallback": False}


def test_run_research_settings_fall_back_on_invalid_snapshot() -> None:
    run = {"workspace_id": uuid.uuid4(), "id": uuid.uuid4()}
    with patch.object(
        db, "get_latest_run_event_payload", return_value={"candidate_themes_count": 999}
    ):
        settings = research._resolve_run_research_settings(MagicMock(), run, None)
    assert settings.candidate_themes_count == 10
    assert settings.research_depth == "standard"


def test_fetch_batches_skip_blank_sources_and_raise_when_all_fail() -> None:
    assert (
        research._fetch_feed_batches(
            [{"feed_url": None}], since=None, feed_adapter=FakeFeedSource()
        )
        == []
    )
    assert (
        research._fetch_site_search_batches(
            [{"domain": "  "}],
            since=None,
            locale="en-US",
            market="US",
            news_search_adapter=_RaisingSearch(),  # type: ignore[arg-type]
        )
        == []
    )
    with pytest.raises(RuntimeError, match="search upstream down"):
        research._fetch_site_search_batches(
            [{"domain": "a.test", "topics": ["erp"]}, {"domain": "b.test"}],
            since=None,
            locale="en-US",
            market="US",
            news_search_adapter=_RaisingSearch(),  # type: ignore[arg-type]
        )


def test_estimate_monthly_cost_rejects_bad_pool_and_depth() -> None:
    with pytest.raises(ValueError, match="between 5 and 30"):
        services.estimate_monthly_cost(3, candidate_themes_count=99)
    with pytest.raises(ValueError, match="Invalid research_depth"):
        services.estimate_monthly_cost(3, research_depth="bogus")


def test_validate_run_overrides_rejects_out_of_range_pool() -> None:
    with pytest.raises(ValueError, match="between 5 and 30"):
        services._validate_run_overrides(candidate_themes_count=2, research_depth=None)


def test_run_week_with_overrides_emits_config_snapshot(
    db_conn: psycopg.Connection[Any],
) -> None:
    ws_id, _slug, user_id, _email = create_m12_workspace_owner_and_brand(
        db_conn,
        slug_prefix="ws-m12-04",
        workspace_prefix="M12-04",
        owner_name="M12-04 Owner",
        brand_payload={
            "voice": "Practical voice",
            "positioning": "Cloud ops software",
            "capabilities": ["Automation"],
            "prohibited_claims": ["Zero errors"],
            "prohibited_phrases": ["magic fix"],
            "cta_rules": ["Book a demo"],
        },
    )
    services.save_campaign(
        db_conn,
        workspace_id=ws_id,
        user_id=user_id,
        locale="en-US",
        market="US",
        articles_per_week=2,
        schedule_cron="0 9 * * 1",
        monthly_cap_usd=Decimal("300.00"),
        run_cap_usd=Decimal("50.00"),
        config={"candidate_themes_count": 10, "research_depth": "standard"},
        name="M12-04 Campaign",
    )
    result = services.run_week(
        db_conn,
        workspace_identifier=str(ws_id),
        offline=True,
        candidate_themes_count=7,
        research_depth="shallow",
    )
    run_id = uuid.UUID(str(result.get("run_id") or result["id"]))
    snap = db.get_latest_run_event_payload(
        db_conn, workspace_id=ws_id, run_id=run_id, event_type="run.config_snapshot"
    )
    assert snap == {"candidate_themes_count": 7, "research_depth": "shallow"}


def test_report_run_meta_falls_back_on_invalid_snapshot() -> None:
    with patch.object(
        db,
        "get_latest_run_event_payload",
        side_effect=[{"candidate_themes_count": 999}, None],
    ):
        meta = services._resolve_report_run_meta(
            MagicMock(), workspace_id=uuid.uuid4(), run_id=uuid.uuid4(), camp_row=None
        )
    assert meta["target_themes_count"] == 10


def test_bulk_reject_topics_guards_and_managed_connection(
    db_conn: psycopg.Connection[Any],
) -> None:
    # H1-02: non-members are denied before the run lookup, so run existence never leaks
    with pytest.raises(PermissionError, match="not a member"):
        services.bulk_reject_topics(
            db_conn, workspace_id=uuid.uuid4(), run_id=uuid.uuid4(), user_id=uuid.uuid4()
        )
    with (
        patch.object(services, "_authorize"),
        pytest.raises(ValueError, match="not found"),
    ):
        services.bulk_reject_topics(
            db_conn, workspace_id=uuid.uuid4(), run_id=uuid.uuid4(), user_id=uuid.uuid4()
        )

    run_id = uuid.uuid4()
    opp_id = uuid.uuid4()
    with (
        patch.object(services, "_authorize"),
        patch.object(db, "get_run", return_value={"campaign_id": uuid.uuid4()}),
        patch.object(services, "_validate_topic_approver"),
        patch.object(db, "list_opportunities", return_value=[{"id": opp_id, "status": "scored"}]),
    ):
        outcome = services.bulk_reject_topics(
            MagicMock(),
            workspace_id=uuid.uuid4(),
            run_id=run_id,
            user_id=uuid.uuid4(),
            opportunity_ids=[uuid.uuid4()],
        )
    assert outcome["rejected_count"] == 0

    managed = MagicMock()
    managed.__enter__.return_value = MagicMock()
    with (
        patch.object(db, "get_connection", return_value=managed),
        patch.object(services, "_authorize"),
        patch.object(services, "_execute_bulk_reject_topics", return_value={"rejected_count": 0}),
    ):
        via_pool = services.bulk_reject_topics(
            workspace_id=uuid.uuid4(), run_id=run_id, user_id=uuid.uuid4()
        )
    assert via_pool == {"rejected_count": 0}


def test_approval_limit_clamps_explicit_request() -> None:
    kwargs: dict[str, Any] = {
        "workspace_id": uuid.uuid4(),
        "run_row": {"id": uuid.uuid4()},
        "camp_row": None,
    }
    assert services._resolve_approval_limit(MagicMock(), requested_limit=99, **kwargs) == 30
    assert services._resolve_approval_limit(MagicMock(), requested_limit=0, **kwargs) == 1


def test_brief_attach_facts_guards_and_failure_logging() -> None:
    no_run_cfg = brief_mod._EvidenceAttachmentConfig()
    assert (
        brief_mod._maybe_extract_attached_facts(
            MagicMock(),
            workspace_id=uuid.uuid4(),
            doc_row={},
            canonical="https://e.test",
            attach_cfg=no_run_cfg,
            cap_state=None,
        )
        is None
    )

    run_cfg = brief_mod._EvidenceAttachmentConfig(run_id=uuid.uuid4())
    with (
        patch.object(brief_mod.budget, "check_run_budget"),
        patch.object(
            brief_mod.research,
            "extract_evidence_facts_for_document",
            side_effect=RuntimeError("llm down"),
        ),
    ):
        brief_mod._maybe_extract_attached_facts(
            MagicMock(),
            workspace_id=uuid.uuid4(),
            doc_row={},
            canonical="https://e.test",
            attach_cfg=run_cfg,
            cap_state={},
        )


def test_open_web_sweep_survives_search_and_extract_failures() -> None:
    deep = resolve_research_profile("deep")
    common: dict[str, Any] = {
        "workspace_id": uuid.uuid4(),
        "opp_title": "Cloud ERP benchmark",
        "locale": "en-US",
        "market": "US",
        "extractor_port": MagicMock(),
        "profile": deep,
        "attach_cfg": brief_mod._EvidenceAttachmentConfig(),
        "cap_state": {},
    }
    brief_mod._run_open_web_evidence_sweep(MagicMock(), search_port=_RaisingSearch(), **common)
    with patch.object(
        brief_mod, "_attach_single_evidence_item", side_effect=RuntimeError("extract failed")
    ) as attach:
        brief_mod._run_open_web_evidence_sweep(MagicMock(), search_port=_HitsSearch(), **common)
    assert attach.called


def test_brief_depth_profile_from_snapshot_and_hydration_without_extractor() -> None:
    opp_ctx = {"workspace_id": uuid.uuid4(), "run_id": uuid.uuid4()}
    with patch.object(db, "get_latest_run_event_payload", return_value={"research_depth": "deep"}):
        profile = brief_mod._resolve_brief_depth_profile(
            MagicMock(), opp_ctx=opp_ctx, explicit_depth=None
        )
    assert profile.depth == "deep"

    snippet_ctx = {
        "workspace_id": uuid.uuid4(),
        "document_meta": {"extraction_status": "snippet_only", "hydration_fallback": True},
    }
    with patch.object(brief_mod, "_resolve_evidence_adapters", return_value=(None, None)):
        ctx, fallback = brief_mod._hydrate_primary_if_needed(
            MagicMock(),
            opp_ctx=snippet_ctx,
            opportunity_id=uuid.uuid4(),
            offline=False,
            adapters=MagicMock(),
            profile=resolve_research_profile("deep"),
            cap_state={"capped": False},
        )
    assert ctx is snippet_ctx
    assert fallback is True


def test_prescore_keyword_lookup_skips_without_provider_or_seed() -> None:
    ids: dict[str, Any] = {
        "workspace_id": uuid.uuid4(),
        "run_id": uuid.uuid4(),
        "locale": "en-US",
        "market": "US",
    }
    assert (
        score._lookup_prescore_keyword_data(
            MagicMock(), {"payload": {"headline": "x"}}, keyword_provider=None, **ids
        )
        is None
    )
    assert (
        score._lookup_prescore_keyword_data(
            MagicMock(),
            {"payload": {}},
            keyword_provider=_KeywordStub(),  # type: ignore[arg-type]
            **ids,
        )
        is None
    )
