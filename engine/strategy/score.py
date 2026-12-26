"""Opportunity scoring engine, code-computed weighted totals, and rubric evaluation.

F09, ADR-002, ADR-004.
"""

from __future__ import annotations

import hashlib
import uuid
from decimal import Decimal
from pathlib import Path
from typing import Any

import psycopg
from pydantic import BaseModel

from engine import budget, config, db, events, llm, seo
from engine.contracts import (
    CampaignConfig,
    Opportunity,
    ResearchDepthProfile,
    ResearchRecord,
    ScoringWeights,
    resolve_research_profile,
)
from engine.integrations.ports import KeywordProviderPort, LLMPort

PROMPT_FILE = Path(__file__).resolve().parent.parent.parent / "prompts" / "score.md"


def get_score_prompt_and_version() -> tuple[str, str]:
    """Load score prompt text and compute deterministic SHA256 prompt version."""
    if not PROMPT_FILE.exists():
        msg = f"Score prompt file not found at {PROMPT_FILE}"
        raise FileNotFoundError(msg)
    content = PROMPT_FILE.read_text(encoding="utf-8")
    prompt_hash = hashlib.sha256(content.encode("utf-8")).hexdigest()[:16]
    return content, f"score.md:{prompt_hash}"


def _prepare_score_input(
    record: ResearchRecord | dict[str, Any],
    brand_profile: Any | None = None,
    industry_pack: Any | None = None,
) -> dict[str, Any]:
    """Format structured research record and strategy context for LLM prompt input."""
    if isinstance(record, ResearchRecord):
        rec_dict = record.model_dump(mode="json")
    else:
        rec_dict = dict(record)

    brand_dict = (
        brand_profile.model_dump(mode="json")
        if isinstance(brand_profile, BaseModel)
        else (dict(brand_profile) if isinstance(brand_profile, dict) else {})
    )
    industry_dict = (
        industry_pack.model_dump(mode="json")
        if isinstance(industry_pack, BaseModel)
        else (dict(industry_pack) if isinstance(industry_pack, dict) else {})
    )

    return {
        "record": {
            "headline": rec_dict.get("headline", ""),
            "source": rec_dict.get("source", ""),
            "url": rec_dict.get("url", ""),
            "summary": rec_dict.get("summary", ""),
            "facts": rec_dict.get("facts", []),
            "entities": rec_dict.get("entities", []),
            "source_type": rec_dict.get("source_type", "news"),
            "published_at": str(rec_dict.get("published_at") or ""),
        },
        "brand": brand_dict,
        "industry": industry_dict,
    }


def _apply_keyword_estimate_flag(opp: Opportunity, keyword_data: Any | None) -> None:
    """Ensure SEO / trend score is flagged is_estimate when keyword metrics are absent (F09 AC2)."""
    opp.trend.is_estimate = (
        keyword_data is None
        or getattr(keyword_data, "search_volume", 0) == 0
        or bool(getattr(keyword_data, "is_estimate", False))
    )


def score_record_with_prompt(  # noqa: PLR0913
    record: ResearchRecord | dict[str, Any],
    *,
    weights: ScoringWeights | None = None,
    brand_profile: dict[str, Any] | None = None,
    industry_pack: dict[str, Any] | None = None,
    llm_adapter: LLMPort | None = None,
    keyword_data: Any | None = None,
    model: str | None = None,
    conn: psycopg.Connection[Any] | None = None,
    workspace_id: uuid.UUID | None = None,
    run_id: uuid.UUID | None = None,
) -> Opportunity:
    """Evaluate record with LLM scoring prompt and compute weighted total in code (F09 AC1).

    A priced adapter needs `conn` and `workspace_id`, so the call is capped and recorded.
    """
    prompt_text, prompt_ver = get_score_prompt_and_version()
    input_payload = _prepare_score_input(record, brand_profile, industry_pack)

    opp: Opportunity = llm.structured_call(
        stage="score",
        model_cls=Opportunity,
        prompt=prompt_text,
        input=input_payload,
        workspace_id=workspace_id,
        run_id=run_id,
        conn=conn,
        plugin=llm.metered_adapter(conn, workspace_id, llm_adapter, run_id),
        prompt_version=prompt_ver,
        model=model,
    )

    opp.compute_weighted_total(weights)
    _apply_keyword_estimate_flag(opp, keyword_data)
    return opp


def score_record(  # noqa: PLR0913
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    run_id: uuid.UUID,
    record_row: dict[str, Any],
    campaign_weights: ScoringWeights | None = None,
    brand_profile: dict[str, Any] | None = None,
    industry_pack: Any | None = None,
    llm_adapter: LLMPort | None = None,
    model: str | None = None,
    keyword_data: Any | None = None,
) -> tuple[Opportunity, dict[str, Any]]:
    """Score a single verified research record and persist opportunity to database."""
    prompt_text, prompt_ver = get_score_prompt_and_version()
    payload = record_row.get("payload") or {}
    record_for_prompt = {
        "headline": payload.get("headline") or record_row.get("title", ""),
        "source": record_row.get("source", ""),
        "url": record_row.get("canonical_url") or record_row.get("url", ""),
        "summary": payload.get("summary", ""),
        "facts": payload.get("facts", []),
        "entities": payload.get("entities", []),
        "source_type": payload.get("source_type", "news"),
        "published_at": record_row.get("published_at"),
    }
    input_payload = _prepare_score_input(record_for_prompt, brand_profile, industry_pack)

    opp: Opportunity = llm.structured_call(
        stage="score",
        model_cls=Opportunity,
        prompt=prompt_text,
        input=input_payload,
        workspace_id=workspace_id,
        run_id=run_id,
        conn=conn,
        plugin=llm_adapter,
        prompt_version=prompt_ver,
        model=model,
    )

    opp.compute_weighted_total(campaign_weights)
    _apply_keyword_estimate_flag(opp, keyword_data)

    scores_data = {
        "novelty": opp.novelty.model_dump(mode="json"),
        "audience_fit": opp.audience_fit.model_dump(mode="json"),
        "brand_fit": opp.brand_fit.model_dump(mode="json"),
        "competitor_gap": opp.competitor_gap.model_dump(mode="json"),
        "trend": opp.trend.model_dump(mode="json"),
        "urgency": opp.urgency.model_dump(mode="json"),
    }

    db_row = db.upsert_opportunity(
        conn,
        workspace_id=workspace_id,
        run_id=run_id,
        record_id=record_row["id"],
        scores=scores_data,
        total=Decimal(str(opp.weighted_total)),
        funnel_stage=opp.funnel_stage.lower(),
        confidence=opp.confidence_level,
        angle=opp.angle,
        status="scored",
    )
    return opp, db_row


def _fetch_verified_records_for_scoring(
    conn: psycopg.Connection[Any],
    workspace_id: uuid.UUID,
    run_id: uuid.UUID,
) -> list[dict[str, Any]]:
    """Retrieve non-duplicate verified research records for this run (F09 AC1)."""
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT rr.id, rr.workspace_id, rr.run_id, rr.document_id,
                   rr.status, rr.schema_version, rr.payload,
                   d.title, d.canonical_url, d.url, d.published_at, d.date_status,
                   s.name AS source
            FROM research_records rr
            JOIN documents d
              ON d.workspace_id = rr.workspace_id AND d.id = rr.document_id
            LEFT JOIN sources s
              ON s.id = d.source_id AND (s.workspace_id = d.workspace_id OR s.workspace_id IS NULL)
            WHERE rr.workspace_id = %(workspace_id)s
              AND rr.run_id = %(run_id)s
              AND rr.status NOT IN ('duplicate', 'failed')
              AND (
                  d.fetch_status = 'not_fetched'
                  OR (d.fetch_status = 'ok' AND (
                      rr.status = 'verified'
                      OR d.date_status = 'verified'
                      OR COALESCE(rr.payload->>'verification_status', '') = 'verified'
                  ))
              )
            ORDER BY rr.created_at ASC
            """,
            {"workspace_id": workspace_id, "run_id": run_id},
        )
        cols = [desc[0] for desc in cur.description] if cur.description else []
        return [dict(zip(cols, row, strict=False)) for row in cur.fetchall()]


def _rank_opportunities_for_run(
    conn: psycopg.Connection[Any],
    workspace_id: uuid.UUID,
    run_id: uuid.UUID,
) -> list[dict[str, Any]]:
    """Assign 1-based ranks to opportunities ordered by total descending."""
    opps = db.list_opportunities(conn, workspace_id=workspace_id, run_id=run_id)
    ranked_opps: list[dict[str, Any]] = []
    for rank_idx, opp in enumerate(opps, start=1):
        updated = db.update_opportunity_rank(
            conn,
            workspace_id=workspace_id,
            opportunity_id=opp["id"],
            rank=rank_idx,
        )
        ranked_opps.append(updated or opp)
    return ranked_opps


def _resolve_scoring_settings(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    run_id: uuid.UUID,
    camp_config: dict[str, Any],
) -> tuple[int, ResearchDepthProfile]:
    merged_cfg = dict(camp_config)
    snap = db.get_latest_run_event_payload(
        conn, workspace_id=workspace_id, run_id=run_id, event_type="run.config_snapshot"
    )
    if snap:
        merged_cfg.update(snap)
    try:
        cfg = CampaignConfig.model_validate(merged_cfg)
    except Exception:
        cfg = CampaignConfig()
    return cfg.candidate_themes_count, resolve_research_profile(cfg.research_depth)


def _filter_prescore_candidates(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    records: list[dict[str, Any]],
    target_count: int,
) -> list[dict[str, Any]]:
    """Filter sitemap-covered and previously rejected records before scoring LLM calls."""
    viable: list[dict[str, Any]] = []
    for rec in records:
        payload = rec.get("payload") or {}
        title = str(payload.get("headline") or rec.get("title") or "")
        canon_url = str(rec.get("canonical_url") or rec.get("url") or "") or None
        if db.find_similar_publication(conn, workspace_id=workspace_id, title=title) is not None:
            continue
        if db.find_rejected_story_match(
            conn, workspace_id=workspace_id, title=title, canonical_url=canon_url
        ):
            continue
        viable.append(rec)
        if len(viable) >= target_count:
            break
    return viable


def _lookup_prescore_keyword_data(  # noqa: PLR0913
    conn: psycopg.Connection[Any],
    record_row: dict[str, Any],
    *,
    keyword_provider: KeywordProviderPort | None,
    workspace_id: uuid.UUID,
    run_id: uuid.UUID,
    locale: str,
    market: str,
) -> Any | None:
    """Look up the seed through the 30-day cache; a paid call is ledgered and capped (ADR-016)."""
    if keyword_provider is None:
        return None
    payload = record_row.get("payload") or {}
    seed = str(payload.get("headline") or record_row.get("title") or "").strip()[:80]
    if not seed:
        return None
    try:
        hits = seo.keywords_for(
            [seed],
            conn=conn,
            workspace_id=workspace_id,
            run_id=run_id,
            locale=locale,
            market=market,
            provider=keyword_provider,
            provider_name=seo.provider_name_for(keyword_provider),
        )
    except (*llm.STOP_RUN_ERRORS, psycopg.Error):
        raise
    except Exception:
        return None
    return hits[0] if hits else None


def _record_partial_shortlist_cap(
    conn: psycopg.Connection[Any],
    run_row: dict[str, Any],
    *,
    scored_count: int,
    target_count: int,
) -> None:
    workspace_id = uuid.UUID(str(run_row["workspace_id"]))
    run_id = uuid.UUID(str(run_row["id"]))
    prev = db.get_latest_run_event_payload(
        conn, workspace_id=workspace_id, run_id=run_id, event_type="run.discovery_summary"
    )
    summary_payload = dict(prev) if prev else {"target_themes_count": target_count}
    summary_payload.update(
        {
            "target_themes_count": target_count,
            "scored_count": scored_count,
            "partial_shortlist": True,
        }
    )
    events.emit(
        conn,
        workspace_id=workspace_id,
        event_type="run.discovery_summary",
        entity_type="run",
        entity_id=run_id,
        payload=summary_payload,
        actor_user_id=run_row.get("created_by"),
    )


def _resolve_scoring_context(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    campaign_row: dict[str, Any] | None,
) -> tuple[ScoringWeights, str, str, Any, Any, dict[str, Any]]:
    camp_config = campaign_row.get("config", {}) if campaign_row else {}
    locale = str((campaign_row or {}).get("locale") or "pt-BR")
    market = str((campaign_row or {}).get("market") or "BR")
    weights_dict = camp_config.get("scoring_weights", {})
    try:
        weights = ScoringWeights(**weights_dict) if weights_dict else ScoringWeights()
    except Exception:
        weights = ScoringWeights()
    brand_row = db.get_current_brand_profile(conn, workspace_id=workspace_id)
    brand_profile = (
        (brand_row.get("payload") or brand_row.get("profile") or {}) if brand_row else {}
    )
    ws_row = db.get_workspace(conn, workspace_id=workspace_id)
    ind_slug = ws_row.get("industry_pack") if ws_row else config.get_default_industry_pack()
    ws_cfg = ws_row.get("config") if ws_row else None
    industry_pack: Any = config.resolve_industry_pack_dict(ind_slug, ws_cfg) if ind_slug else {}
    return weights, locale, market, brand_profile, industry_pack, camp_config


def score_run(
    conn: psycopg.Connection[Any],
    run_row: dict[str, Any],
    *,
    llm_adapter: LLMPort | None = None,
    keyword_provider: KeywordProviderPort | None = None,
    model: str | None = None,
) -> list[dict[str, Any]]:
    """Execute opportunity scoring stage across bounded verified records for a run (F09 AC1)."""
    ws_id = uuid.UUID(str(run_row["workspace_id"]))
    run_id = uuid.UUID(str(run_row["id"]))
    campaign_row = db.get_campaign(conn, workspace_id=ws_id, campaign_id=run_row["campaign_id"])
    weights, locale, market, brand_profile, industry_pack, camp_config = _resolve_scoring_context(
        conn, workspace_id=ws_id, campaign_row=campaign_row
    )
    target_count, profile = _resolve_scoring_settings(
        conn, workspace_id=ws_id, run_id=run_id, camp_config=camp_config
    )
    records = _fetch_verified_records_for_scoring(conn, ws_id, run_id)
    viable_records = _filter_prescore_candidates(
        conn, workspace_id=ws_id, records=records, target_count=target_count
    )
    scored_count = 0
    for rec in viable_records:
        try:
            kw_data = (
                _lookup_prescore_keyword_data(
                    conn,
                    rec,
                    keyword_provider=keyword_provider,
                    workspace_id=ws_id,
                    run_id=run_id,
                    locale=locale,
                    market=market,
                )
                if profile.pre_score_seo_volume
                else None
            )
            score_record(
                conn,
                workspace_id=ws_id,
                run_id=run_id,
                record_row=rec,
                campaign_weights=weights,
                brand_profile=brand_profile,
                industry_pack=industry_pack,
                llm_adapter=llm_adapter,
                model=model,
                keyword_data=kw_data,
            )
            scored_count += 1
        except budget.BudgetCapReached:
            _record_partial_shortlist_cap(
                conn,
                run_row,
                scored_count=scored_count,
                target_count=target_count,
            )
            break

    return _rank_opportunities_for_run(conn, ws_id, run_id)
