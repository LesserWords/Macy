"""Isolated editorial review stage after the rubric passes, before Gate 2 (M18-02, F14)."""

from __future__ import annotations

import hashlib
import logging
import uuid
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import psycopg
from pydantic import ValidationError

from engine import db, llm
from engine.contracts import (
    BrandProfile,
    ContentDraft,
    EditorialBrief,
    Finding,
    QualityReport,
    ReviewReport,
)
from engine.integrations.ports import ExtractorPort, LLMPort, NewsSearchPort
from engine.quality.sameness import SamenessReport, check_sameness

logger = logging.getLogger(__name__)

PROMPT_FILE = Path(__file__).resolve().parent.parent.parent / "prompts" / "review.md"
SERP_TOP = 3
SERP_CHARS = 4000
SERP_TTL = timedelta(days=7)
# Fixed severity and route per criterion: the reviewer names the problem, code decides routing.
REVIEW_CRITERIA: dict[str, tuple[str, str]] = {
    "invented_experience": ("critical", "write"),
    "unsupported_claim": ("critical", "write"),
    "generic_section": ("major", "write"),
    "serp_gap": ("major", "brief"),
    "voice_drift": ("minor", "write"),
}

SERP_CRITERIA = {"generic_section", "serp_gap"}
SerpAdapters = tuple[NewsSearchPort | None, ExtractorPort | None]


@dataclass(frozen=True)
class ReviewInput:
    """Everything the reviewer may see; never the writer prompt."""

    ctx: dict[str, Any]
    draft: ContentDraft
    brief: EditorialBrief
    brand: BrandProfile
    evidence: Sequence[dict[str, Any]]
    locale: str
    funnel_stage: str


def get_review_prompt_and_version() -> tuple[str, str]:
    """Load prompts/review.md and return (content, sha256 version tag)."""
    body = PROMPT_FILE.read_text(encoding="utf-8")
    return body, f"review.md:{hashlib.sha256(body.encode('utf-8')).hexdigest()[:16]}"


def _digest_entry(title: str, url: str, text: str) -> dict[str, Any]:
    headings = [ln.lstrip("#").strip() for ln in text.splitlines() if ln.startswith("#")]
    return {
        "title": title,
        "url": url,
        "words": len(text.split()),
        "headings": headings[:20],
        "excerpt": text[:SERP_CHARS],
    }


def build_serp_digest(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    keyword: str,
    locale: str,
    adapters: SerpAdapters,
) -> dict[str, Any] | None:
    """Top results for the keyword, cached 7 days per workspace; None without a search plugin."""
    news_search, extractor = adapters
    if news_search is None or not keyword.strip():
        return None
    since = datetime.now(UTC) - SERP_TTL
    cached = db.find_recent_serp_digest(
        conn, workspace_id=workspace_id, keyword=keyword, since=since
    )
    if cached is not None:
        return cached
    market = locale.split("-")[-1]
    try:
        hits = news_search.search(keyword, locale, market)[:SERP_TOP]
        results = []
        for hit in hits:
            text = hit.summary or ""
            if extractor is not None:
                page = extractor.extract(hit.url)
                text = str((page.raw or {}).get("extracted_text") or text)
            results.append(_digest_entry(hit.headline, hit.url, text))
    except Exception:  # noqa: BLE001 - a failed digest must not block the draft
        logger.warning("SERP digest failed for keyword %r", keyword, exc_info=True)
        return None
    return {"keyword": keyword, "results": results}


def _normalize(raw: ReviewReport, sameness: SamenessReport, *, has_serp: bool) -> ReviewReport:
    allowed = REVIEW_CRITERIA if has_serp else REVIEW_CRITERIA.keys() - SERP_CRITERIA
    findings = [
        Finding(
            criterion=f.criterion,
            severity=REVIEW_CRITERIA[f.criterion][0],
            detail=f.detail,
            responsible_module=REVIEW_CRITERIA[f.criterion][1],
            quote=f.quote,
        )
        for f in raw.findings
        if f.criterion in allowed
    ]
    findings += sameness.findings
    blocking = any(f.severity in {"critical", "major"} for f in findings)
    verdict = raw.verdict.strip().upper()
    if verdict != "REJECT":
        verdict = "REVISION" if blocking else "PASS"
    return ReviewReport(verdict=verdict, findings=findings, human_input_notes=raw.human_input_notes)


def _parse_draft(payload: dict[str, Any]) -> ContentDraft | None:
    # ponytail: older payloads (e.g. a string `cta`) are left out of the comparison
    try:
        return ContentDraft.model_validate(payload)
    except ValidationError:
        return None


def _review_model(adapter: LLMPort, explicit: str | None) -> str | None:
    stage_map = getattr(getattr(adapter, "settings", None), "models_by_stage", None)
    stages = stage_map if isinstance(stage_map, dict) else {}
    return explicit or stages.get("review") or stages.get("evaluate")


def review_draft(  # noqa: PLR0913
    conn: psycopg.Connection[Any],
    item: ReviewInput,
    *,
    llm_adapter: LLMPort,
    model: str | None,
    serp_adapters: Callable[[uuid.UUID], SerpAdapters] | None,
) -> ReviewReport:
    """Run sameness, the SERP digest and the isolated reviewer; persist the review report."""
    ws_id = uuid.UUID(str(item.ctx["workspace_id"]))
    draft_id = uuid.UUID(str(item.ctx["id"]))
    run_id = uuid.UUID(str(item.ctx["run_id"]))
    recent = db.list_recent_drafts(
        conn,
        workspace_id=ws_id,
        exclude_opportunity_id=uuid.UUID(str(item.ctx["opportunity_id"])),
    )
    sameness = check_sameness(item.draft, [d for r in recent if (d := _parse_draft(r["payload"]))])
    serp = build_serp_digest(
        conn,
        workspace_id=ws_id,
        keyword=item.brief.primary_keyword,
        locale=item.locale,
        adapters=serp_adapters(run_id) if serp_adapters else (None, None),
    )
    prompt, prompt_ver = get_review_prompt_and_version()
    review_model = _review_model(llm_adapter, model)
    raw = llm.structured_call(
        stage="review",
        model_cls=ReviewReport,
        prompt=prompt,
        input={
            "locale": item.locale,
            "funnel_stage": item.funnel_stage,
            "draft": item.draft.model_dump(mode="json", exclude={"schema_version"}),
            "brief": item.brief.model_dump(mode="json"),
            "evidence_documents": list(item.evidence),
            "brand_profile": item.brand.model_dump(mode="json"),
            "serp_digest": serp["results"] if serp else None,
            "sameness": sameness.signals,
        },
        workspace_id=ws_id,
        run_id=run_id,
        conn=conn,
        plugin=llm_adapter,
        reasoning_effort="high",
        prompt_version=prompt_ver,
        model=review_model,
    )
    report = _normalize(raw, sameness, has_serp=serp is not None)
    db.upsert_review_report(
        conn,
        workspace_id=ws_id,
        draft_id=draft_id,
        verdict=report.verdict.lower(),
        findings=[f.model_dump(mode="json") for f in report.findings],
        human_input_notes=report.human_input_notes,
        sameness=sameness.signals,
        serp_digest=serp,
        reviewer_model=review_model or "default",
        prompt_version=prompt_ver,
    )
    return report


def merge_into_quality_report(report: QualityReport, review: ReviewReport) -> QualityReport:
    """Route a non-passing review through the evaluator's revision loop and cap."""
    if review.verdict == "PASS":
        return report
    return QualityReport(
        verdict=review.verdict,
        score=report.score,
        findings=[*report.findings, *review.findings],
    )
