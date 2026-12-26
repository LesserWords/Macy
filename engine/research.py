"""Research collection, URL canonicalisation, date verification, and LLM extraction (F07)."""

from __future__ import annotations

import functools
import hashlib
import logging
import posixpath
import re
import unicodedata
import uuid
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import psycopg
from lingua import Language, LanguageDetector, LanguageDetectorBuilder
from pydantic import BaseModel, Field

from engine import db, events, llm
from engine.config import load_prompt
from engine.contracts import (
    CITABLE_FETCH_STATUSES,
    CampaignConfig,
    ResearchDepthProfile,
    ResearchRecord,
    compute_max_per_source,
    resolve_research_profile,
)
from engine.integrations.ports import ExtractorPort, FeedSourcePort, LLMPort, NewsSearchPort

TRACKING_PARAM_EXACT: frozenset[str] = frozenset(
    {
        "fbclid",
        "gclid",
        "dclid",
        "msclkid",
        "twclid",
        "mc_cid",
        "mc_eid",
        "_hsenc",
        "_hsmi",
        "hsctatracking",
        "igshid",
        "yclid",
        "ref",
        "ref_src",
        "ref_url",
        "rb_clickid",
        "vero_id",
        "oly_enc_id",
        "oly_anon_id",
    }
)

URL_DATE_PATTERN = re.compile(r"/(20\d{2})[/-](0[1-9]|1[0-2])[/-](0[1-9]|[12]\d|3[01])(?:/|$|-)")
DEFAULT_TRIGRAM_THRESHOLD: float = 0.6
DEDUP_WINDOW_DAYS: int = 14


def trigram_similarity(conn: psycopg.Connection[Any], title_a: str, title_b: str) -> float:
    """Compute PostgreSQL pg_trgm similarity between two title strings."""
    with conn.cursor() as cur:
        cur.execute("SELECT similarity(%s, %s)", (title_a, title_b))
        row = cur.fetchone()
        return float(row[0]) if row and row[0] is not None else 0.0


def is_near_duplicate_title(
    conn: psycopg.Connection[Any],
    title_a: str,
    title_b: str,
    threshold: float = DEFAULT_TRIGRAM_THRESHOLD,
) -> bool:
    """Return True if trigram similarity meets or exceeds the threshold."""
    return trigram_similarity(conn, title_a, title_b) >= threshold


class LLMExtractedResearch(BaseModel):
    """Structured output schema for the research LLM extraction step."""

    headline: str
    summary: str
    facts: list[str] = Field(default_factory=list)
    entities: list[str] = Field(default_factory=list)
    event_date: date | None = None
    source_type: str = "news"


def _is_tracking_param(key: str) -> bool:
    lowered = key.strip().lower()
    return lowered.startswith("utm_") or lowered in TRACKING_PARAM_EXACT


def _normalize_url_path(raw_path: str) -> str:
    if not raw_path or raw_path == "/":
        return "/"
    collapsed = re.sub(r"/+", "/", "/" + raw_path.lstrip("/"))
    return posixpath.normpath(collapsed)


def _format_netloc(scheme: str, hostname: str, port: int | None) -> str:
    default_port = 80 if scheme == "http" else 443
    if port is None or port == default_port:
        return hostname
    return f"{hostname}:{port}"


def canonicalize_url(url: str) -> str:
    """Normalize a URL deterministically and strip tracking query parameters and fragments."""
    cleaned = url.strip()
    if not cleaned:
        msg = "Invalid URL: empty string"
        raise ValueError(msg)

    # No error repeats the URL: this text reaches run errors, events and logs.
    try:
        parsed = urlsplit(cleaned)
        port = parsed.port
    except ValueError:
        msg = "Invalid URL: malformed host or port"
        raise ValueError(msg) from None
    scheme = parsed.scheme.lower()
    if scheme not in ("http", "https") or not parsed.hostname:
        msg = "Invalid URL: use http or https and a host name"
        raise ValueError(msg)

    netloc = _format_netloc(scheme, parsed.hostname.lower(), port)
    path = _normalize_url_path(parsed.path)

    kept_params = [
        (k, v)
        for k, v in parse_qsl(parsed.query, keep_blank_values=True)
        if not _is_tracking_param(k)
    ]
    kept_params.sort(key=lambda pair: (pair[0], pair[1]))
    query = urlencode(kept_params, doseq=True)

    return urlunsplit((scheme, netloc, path, query, ""))


def _ensure_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def infer_date_from_url(url: str) -> datetime | None:
    """Attempt to infer a publication date (YYYY/MM/DD or YYYY-MM-DD) from the URL path."""
    match = URL_DATE_PATTERN.search(url)
    if not match:
        return None
    year, month, day = int(match.group(1)), int(match.group(2)), int(match.group(3))
    try:
        return datetime(year, month, day, 0, 0, tzinfo=UTC)
    except ValueError:
        return None


def resolve_date_status(
    published_at: datetime | None,
    *,
    url: str = "",
    inferred_at: datetime | None = None,
    now: datetime | None = None,
) -> tuple[datetime | None, str]:
    """Resolve publication timestamp and date_status ('verified' | 'inferred' | 'unverified')."""
    ref_now = _ensure_utc(now) or datetime.now(UTC)
    max_allowed = ref_now + timedelta(hours=24)

    explicit = _ensure_utc(published_at)
    if explicit is not None:
        if explicit > max_allowed:
            return None, "unverified"
        return explicit, "verified"

    candidate_inferred = _ensure_utc(inferred_at) or infer_date_from_url(url)
    if candidate_inferred is not None and candidate_inferred <= max_allowed:
        return candidate_inferred, "inferred"

    return None, "unverified"


def cap_confidence(confidence: str | float, date_status: str) -> str | float:
    """Cap record/opportunity confidence at 'medium' (or 0.6) when date_status is 'unverified'."""
    if date_status != "unverified":
        return confidence
    if isinstance(confidence, str):
        return "medium" if confidence == "high" else confidence
    return min(confidence, 0.6)


@functools.lru_cache(maxsize=1)
def _get_language_detector() -> LanguageDetector:
    return LanguageDetectorBuilder.from_languages(
        Language.PORTUGUESE,
        Language.ENGLISH,
    ).build()


_LONG_WORD_RE = re.compile(r"(\S{60})(?=\S)")


def detect_language(text: str | None) -> str | None:
    """Detect primary BCP-47 language tag ('pt' or 'en') using lingua-py."""
    if not text or not text.strip():
        return None
    # The detector and NFC are slow on one very long word, so the split comes first.
    # The detector does not know an accent that is apart from its letter, so NFC joins them.
    sample = unicodedata.normalize("NFC", _LONG_WORD_RE.sub(r"\1 ", text))
    detected = _get_language_detector().detect_language_of(sample)
    if detected is None:
        return None
    return "pt" if detected == Language.PORTUGUESE else "en"


def _upsert_document_from_extracted(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    source_id: uuid.UUID | None,
    item: ResearchRecord,
    extracted: ResearchRecord,
) -> dict[str, Any]:
    raw_meta = extracted.raw or {}
    fetch_status = str(raw_meta.get("fetch_status", "ok"))
    http_status = raw_meta.get("http_status")
    extracted_text: str | None = raw_meta.get("extracted_text")
    content_hash = (
        hashlib.sha256(extracted_text.encode("utf-8")).digest() if extracted_text else None
    )
    lang = detect_language(extracted_text)

    pub_candidate = extracted.published_at or item.published_at
    canonical = canonicalize_url(extracted.canonical_url or item.canonical_url or item.url)
    resolved_pub, date_status = resolve_date_status(pub_candidate, url=canonical)
    if raw_meta.get("date_status") == "inferred" and date_status == "verified":
        date_status = "inferred"

    meta = {
        "author": raw_meta.get("author"),
        "site_name": raw_meta.get("site_name") or item.source,
        "outbound_links": raw_meta.get("outbound_links", []),
    }
    return db.upsert_document(
        conn,
        workspace_id=workspace_id,
        source_id=source_id,
        url=item.url,
        canonical_url=canonical,
        content_hash=content_hash,
        title=extracted.headline or item.headline,
        lang=lang,
        published_at=resolved_pub,
        date_status=date_status,
        fetch_status=fetch_status,
        http_status=int(http_status) if isinstance(http_status, int) else None,
        extracted_text=extracted_text,
        meta=meta,
    )


def _run_llm_research_extraction(  # noqa: PLR0913
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    run_id: uuid.UUID,
    doc_row: dict[str, Any],
    source_name: str,
    source_role: str,
    llm_adapter: LLMPort | None,
) -> ResearchRecord:
    prompt_template = load_prompt("extract_research")
    text_body = doc_row.get("extracted_text") or doc_row["title"]
    full_prompt = (
        f"{prompt_template}\n\n"
        f"Source: {source_name} (role: {source_role})\n"
        f"URL: {doc_row['canonical_url']}\n"
        f"Title: {doc_row['title']}\n\n"
        f"Content:\n{text_body}"
    )
    llm_out = llm.structured_call(
        conn=conn,
        workspace_id=workspace_id,
        run_id=run_id,
        stage="research",
        model_cls=LLMExtractedResearch,
        prompt=full_prompt,
        input={
            "url": doc_row["canonical_url"],
            "title": doc_row["title"],
            "source": source_name,
        },
        plugin=llm_adapter,
        prompt_version="extract_research.md",
    )
    return ResearchRecord(
        schema_version=1,
        headline=llm_out.headline,
        source=source_name,
        url=doc_row["url"],
        canonical_url=doc_row["canonical_url"],
        published_at=doc_row["published_at"],
        event_date=llm_out.event_date,
        summary=llm_out.summary,
        facts=llm_out.facts,
        entities=llm_out.entities,
        source_type=llm_out.source_type or source_role,
        verification_status=doc_row["date_status"],
    )


def _mark_hydration_fallback(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    doc_row: dict[str, Any],
    warning: str,
) -> dict[str, Any]:
    meta = dict(doc_row.get("meta") or {})
    meta["hydration_fallback"] = True
    meta["hydration_warning"] = warning
    db.upsert_document(
        conn,
        workspace_id=workspace_id,
        source_id=doc_row.get("source_id"),
        url=str(doc_row["url"]),
        canonical_url=str(doc_row["canonical_url"]),
        title=str(doc_row["title"]),
        published_at=doc_row.get("published_at"),
        date_status=str(doc_row.get("date_status") or "unverified"),
        fetch_status=str(doc_row.get("fetch_status") or "ok"),
        extracted_text=doc_row.get("extracted_text"),
        meta=meta,
    )
    return {"hydrated": False, "hydration_fallback": True, "warning": warning}


def _persist_hydrated_doc(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    doc_row: dict[str, Any],
    extracted: ResearchRecord,
) -> dict[str, Any]:
    raw_meta = extracted.raw or {}
    old_meta = dict(doc_row.get("meta") or {})
    full_text = str(raw_meta.get("extracted_text") or extracted.summary or "")
    new_meta = dict(old_meta)
    new_meta["extraction_status"] = "hydrated"
    new_meta["hydration_fallback"] = False
    new_meta.pop("hydration_warning", None)
    if full_text:
        new_meta["summary"] = extracted.summary or new_meta.get("summary") or ""
        new_meta["facts"] = extracted.facts or new_meta.get("facts") or []
    http_raw = raw_meta.get("http_status")
    return db.upsert_document(
        conn,
        workspace_id=workspace_id,
        source_id=doc_row.get("source_id"),
        url=str(doc_row["url"]),
        canonical_url=str(doc_row["canonical_url"]),
        title=extracted.headline or str(doc_row["title"]),
        published_at=extracted.published_at or doc_row.get("published_at"),
        date_status=str(doc_row.get("date_status") or "verified"),
        fetch_status="ok",
        http_status=int(http_raw) if isinstance(http_raw, int) else None,
        extracted_text=full_text or doc_row.get("extracted_text"),
        meta=new_meta,
    )


def _enrich_hydrated_doc_with_llm(  # noqa: PLR0913
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    document_id: uuid.UUID,
    run_id: uuid.UUID,
    updated_doc: dict[str, Any],
    llm_adapter: LLMPort | None,
) -> None:
    final_meta = dict(updated_doc.get("meta") or {})
    source_name = str(final_meta.get("site_name") or "Primary Source")
    source_role = str(final_meta.get("source_role") or "news")
    try:
        record = _run_llm_research_extraction(
            conn,
            workspace_id=workspace_id,
            run_id=run_id,
            doc_row=updated_doc,
            source_name=source_name,
            source_role=source_role,
            llm_adapter=llm_adapter,
        )
    except llm.STOP_RUN_ERRORS:
        raise
    except Exception as exc:
        _LOG.warning("Hydration LLM extraction skipped for %s: %s", document_id, exc)
        return
    final_meta["summary"] = record.summary
    final_meta["facts"] = list(record.facts)
    final_meta["extraction_status"] = "hydrated"
    db.upsert_document(
        conn,
        workspace_id=workspace_id,
        source_id=updated_doc.get("source_id"),
        url=str(updated_doc["url"]),
        canonical_url=str(updated_doc["canonical_url"]),
        title=str(updated_doc["title"]),
        published_at=updated_doc.get("published_at"),
        date_status=str(updated_doc.get("date_status") or "verified"),
        fetch_status="ok",
        extracted_text=updated_doc.get("extracted_text"),
        meta=final_meta,
    )
    payload = record.model_dump(mode="json")
    payload["extraction_status"] = "hydrated"
    db.upsert_research_record(
        conn,
        workspace_id=workspace_id,
        run_id=run_id,
        document_id=document_id,
        status="extracted",
        schema_version=record.schema_version,
        payload=payload,
    )


def hydrate_primary_document(  # noqa: PLR0913
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    document_id: uuid.UUID,
    run_id: uuid.UUID,
    extractor_adapter: ExtractorPort,
    llm_adapter: LLMPort | None = None,
) -> dict[str, Any]:
    """Lazily hydrate a snippet_only primary document once with snippet fallback (ADR-035)."""
    doc_row = db.get_document(conn, workspace_id=workspace_id, document_id=document_id)
    if doc_row is None:
        return {"hydrated": False, "hydration_fallback": False}

    meta = dict(doc_row.get("meta") or {})
    if meta.get("extraction_status") != "snippet_only":
        return {"hydrated": False, "hydration_fallback": bool(meta.get("hydration_fallback"))}

    target_url = str(doc_row.get("canonical_url") or doc_row["url"])
    try:
        extracted = extractor_adapter.extract(target_url)
    except Exception as exc:
        return _mark_hydration_fallback(
            conn, workspace_id=workspace_id, doc_row=doc_row, warning=str(exc)
        )

    fetch_status = str((extracted.raw or {}).get("fetch_status", "ok"))
    if fetch_status != "ok":
        return _mark_hydration_fallback(
            conn,
            workspace_id=workspace_id,
            doc_row=doc_row,
            warning=f"Hydration fetch_status={fetch_status}",
        )

    updated_doc = _persist_hydrated_doc(
        conn, workspace_id=workspace_id, doc_row=doc_row, extracted=extracted
    )
    _enrich_hydrated_doc_with_llm(
        conn,
        workspace_id=workspace_id,
        document_id=document_id,
        run_id=run_id,
        updated_doc=updated_doc,
        llm_adapter=llm_adapter,
    )
    return {"hydrated": True, "hydration_fallback": False}


def extract_evidence_facts_for_document(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    run_id: uuid.UUID,
    doc_row: dict[str, Any],
    llm_adapter: LLMPort | None,
) -> list[str]:
    """Run LLM fact extraction on an evidence document and persist extracted facts."""
    meta = dict(doc_row.get("meta") or {})
    source_name = str(meta.get("source_name") or "Evidence")
    source_role = str(meta.get("source_role") or "data")
    record = _run_llm_research_extraction(
        conn,
        workspace_id=workspace_id,
        run_id=run_id,
        doc_row=doc_row,
        source_name=source_name,
        source_role=source_role,
        llm_adapter=llm_adapter,
    )
    meta["facts"] = list(record.facts)
    if record.summary:
        meta["summary"] = record.summary
    db.upsert_document(
        conn,
        workspace_id=workspace_id,
        source_id=doc_row.get("source_id"),
        url=str(doc_row["url"]),
        canonical_url=str(doc_row["canonical_url"]),
        title=str(doc_row["title"]),
        published_at=doc_row.get("published_at"),
        date_status=str(doc_row.get("date_status") or "verified"),
        fetch_status=str(doc_row.get("fetch_status") or "ok"),
        extracted_text=doc_row.get("extracted_text"),
        meta=meta,
    )
    return list(record.facts)


def process_feed_item(  # noqa: PLR0913
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    run_id: uuid.UUID,
    source_row: dict[str, Any],
    item: ResearchRecord,
    extractor_adapter: ExtractorPort,
    llm_adapter: LLMPort | None = None,
) -> dict[str, Any]:
    """Extract a feed item, persist document, and run LLM extraction with failure isolation."""
    extracted = extractor_adapter.extract(item.url)
    doc_row = _upsert_document_from_extracted(
        conn,
        workspace_id=workspace_id,
        source_id=source_row.get("id"),
        item=item,
        extracted=extracted,
    )

    if doc_row["fetch_status"] != "ok":
        return db.upsert_research_record(
            conn,
            workspace_id=workspace_id,
            run_id=run_id,
            document_id=doc_row["id"],
            status="failed",
            schema_version=1,
            payload={
                "error": f"Document fetch_status={doc_row['fetch_status']}",
                "url": doc_row["canonical_url"],
            },
        )

    try:
        record = _run_llm_research_extraction(
            conn,
            workspace_id=workspace_id,
            run_id=run_id,
            doc_row=doc_row,
            source_name=str(source_row.get("name", item.source)),
            source_role=str(source_row.get("role", "news")),
            llm_adapter=llm_adapter,
        )
    except llm.STOP_RUN_ERRORS:
        raise
    except Exception as exc:
        return db.upsert_research_record(
            conn,
            workspace_id=workspace_id,
            run_id=run_id,
            document_id=doc_row["id"],
            status="failed",
            schema_version=1,
            payload={
                "error": str(exc),
                "url": doc_row["canonical_url"],
            },
        )

    return db.upsert_research_record(
        conn,
        workspace_id=workspace_id,
        run_id=run_id,
        document_id=doc_row["id"],
        status="extracted",
        schema_version=record.schema_version,
        payload=record.model_dump(mode="json"),
    )


def _process_collected_items(  # noqa: PLR0913
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    run_id: uuid.UUID,
    source_row: dict[str, Any],
    items: list[ResearchRecord],
    seen_canonicals: set[str],
    extractor_adapter: ExtractorPort,
    llm_adapter: LLMPort | None,
) -> list[dict[str, Any]]:
    collected: list[dict[str, Any]] = []
    for item in items:
        canonical = canonicalize_url(item.canonical_url or item.url)
        if canonical in seen_canonicals:
            continue
        seen_canonicals.add(canonical)
        rr_row = process_feed_item(
            conn,
            workspace_id=workspace_id,
            run_id=run_id,
            source_row=source_row,
            item=item,
            extractor_adapter=extractor_adapter,
            llm_adapter=llm_adapter,
        )
        collected.append(rr_row)
    return collected


def _list_pack_sources(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    include_shared: bool = True,
) -> list[dict[str, Any]]:
    """List the workspace's own sources and the shared sources of its industry pack only."""
    workspace = db.get_workspace(conn, workspace_id=workspace_id)
    if workspace is None:
        msg = f"Workspace {workspace_id} not found"
        raise ValueError(msg)
    return db.list_sources(
        conn,
        workspace_id=workspace_id,
        industry_pack=str(workspace["industry_pack"]),
        include_shared=include_shared,
    )


def _resolve_sources_by_mode(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    fetch_mode: str,
    required_field: str,
    sources: list[dict[str, Any]] | None,
) -> list[dict[str, Any]]:
    if sources is not None:
        return sources
    return [
        s
        for s in _list_pack_sources(conn, workspace_id=workspace_id)
        if s.get("enabled") and s.get("fetch_mode") == fetch_mode and s.get(required_field)
    ]


_LOG = logging.getLogger(__name__)


def _warn_no_sources(conn: psycopg.Connection[Any], workspace_id: uuid.UUID) -> None:
    workspace = db.get_workspace(conn, workspace_id=workspace_id)
    pack = str(workspace["industry_pack"]) if workspace else ""
    _LOG.warning(
        "run has no enabled sources (workspace %s, pack %s); check the sources in Settings, "
        "and seed the pack only if it was never seeded",
        workspace_id,
        pack,
    )


def collect_feed_sources(  # noqa: PLR0913
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    run_id: uuid.UUID,
    since: datetime | None,
    feed_adapter: FeedSourcePort,
    extractor_adapter: ExtractorPort,
    llm_adapter: LLMPort | None = None,
    sources: list[dict[str, Any]] | None = None,
    seen_canonicals: set[str] | None = None,
) -> list[dict[str, Any]]:
    """Poll enabled feed sources, canonicalize URLs, extract documents, and store records."""
    source_rows = _resolve_sources_by_mode(
        conn,
        workspace_id=workspace_id,
        fetch_mode="feed",
        required_field="feed_url",
        sources=sources,
    )
    seen = seen_canonicals if seen_canonicals is not None else set()
    results: list[dict[str, Any]] = []
    failures: list[Exception] = []

    for src in source_rows:
        feed_url = src.get("feed_url")
        if not feed_url:
            continue
        try:
            items = feed_adapter.fetch_feed(str(feed_url), since=since)
        except Exception as exc:
            failures.append(exc)
            _LOG.warning("research feed source skipped (%s): %s", src.get("domain"), exc)
            continue
        results.extend(
            _process_collected_items(
                conn,
                workspace_id=workspace_id,
                run_id=run_id,
                source_row=src,
                items=items,
                seen_canonicals=seen,
                extractor_adapter=extractor_adapter,
                llm_adapter=llm_adapter,
            )
        )

    if failures and not results and len(failures) == len(source_rows):
        raise failures[0]
    return results


def collect_site_search_sources(  # noqa: PLR0913
    conn: psycopg.Connection[Any],
    *,
    locale: str,
    market: str,
    since: date | None,
    news_search_adapter: NewsSearchPort,
    extractor_adapter: ExtractorPort,
    workspace_id: uuid.UUID,
    run_id: uuid.UUID,
    seen_canonicals: set[str] | None = None,
    sources: list[dict[str, Any]] | None = None,
    llm_adapter: LLMPort | None = None,
) -> list[dict[str, Any]]:
    """Query enabled site_search sources scoped to their domain through NewsSearchPort."""
    seen = set() if seen_canonicals is None else seen_canonicals
    collected_rows: list[dict[str, Any]] = []
    failures: list[Exception] = []
    target_sources = _resolve_sources_by_mode(
        conn,
        workspace_id=workspace_id,
        fetch_mode="site_search",
        required_field="domain",
        sources=sources,
    )

    for src in target_sources:
        domain = str(src.get("domain") or "").strip().lower()
        if not domain:
            continue
        topics = [str(t).strip() for t in (src.get("topics") or []) if str(t).strip()]
        domain_query = f"site:{domain} {' '.join(topics)}".strip()
        try:
            found_items = news_search_adapter.search(
                domain_query,
                locale=locale,
                market=market,
                since=since,
            )
        except Exception as exc:
            failures.append(exc)
            _LOG.warning("research site search skipped (%s): %s", domain, exc)
            continue
        batch = _process_collected_items(
            conn,
            workspace_id=workspace_id,
            run_id=run_id,
            source_row=src,
            items=found_items,
            seen_canonicals=seen,
            extractor_adapter=extractor_adapter,
            llm_adapter=llm_adapter,
        )
        collected_rows.extend(batch)

    if failures and not collected_rows and len(failures) == len(target_sources):
        raise failures[0]
    return collected_rows


@dataclass(frozen=True)
class _RunResearchSettings:
    candidate_themes_count: int
    research_depth: str
    profile: ResearchDepthProfile
    auto_widen_window: bool
    max_per_source: int | None


def _resolve_run_research_settings(
    conn: psycopg.Connection[Any],
    run: dict[str, Any],
    campaign: dict[str, Any] | None,
) -> _RunResearchSettings:
    raw_cfg: dict[str, Any] = {}
    if campaign and isinstance(campaign.get("config"), dict):
        raw_cfg.update(campaign["config"])
    ws_id = uuid.UUID(str(run["workspace_id"]))
    run_id = uuid.UUID(str(run["id"]))
    snap = db.get_latest_run_event_payload(
        conn, workspace_id=ws_id, run_id=run_id, event_type="run.config_snapshot"
    )
    if snap:
        raw_cfg.update(snap)
    try:
        cfg = CampaignConfig.model_validate(raw_cfg)
    except Exception:
        cfg = CampaignConfig()
    profile = resolve_research_profile(cfg.research_depth)
    return _RunResearchSettings(
        candidate_themes_count=cfg.candidate_themes_count,
        research_depth=cfg.research_depth,
        profile=profile,
        auto_widen_window=cfg.auto_widen_window,
        max_per_source=cfg.max_per_source,
    )


def _process_snippet_only_item(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    run_id: uuid.UUID,
    source_row: dict[str, Any],
    item: ResearchRecord,
) -> dict[str, Any]:
    """Persist verified headline+snippet without full URL scrape or LLM extraction."""
    canonical = canonicalize_url(item.canonical_url or item.url)
    resolved_pub, date_status = resolve_date_status(item.published_at, url=canonical)
    source_name = str(source_row.get("name", item.source))
    source_role = str(source_row.get("role", "news"))
    extracted_text = item.summary or item.headline
    doc_row = db.upsert_document(
        conn,
        workspace_id=workspace_id,
        source_id=source_row.get("id"),
        url=item.url,
        canonical_url=canonical,
        title=item.headline,
        published_at=resolved_pub,
        date_status=date_status,
        fetch_status="ok",
        extracted_text=extracted_text,
        meta={
            "site_name": source_name,
            "source_role": source_role,
            "summary": item.summary,
            "facts": list(item.facts),
            "entities": list(item.entities),
            "extraction_status": "snippet_only",
        },
    )
    record = ResearchRecord(
        schema_version=1,
        headline=item.headline,
        source=source_name,
        url=doc_row["url"],
        canonical_url=doc_row["canonical_url"],
        published_at=doc_row["published_at"],
        event_date=item.event_date,
        summary=item.summary or item.headline,
        facts=list(item.facts),
        entities=list(item.entities),
        source_type=item.source_type or source_role,
        verification_status=doc_row["date_status"],
    )
    payload = record.model_dump(mode="json")
    payload["extraction_status"] = "snippet_only"
    return db.upsert_research_record(
        conn,
        workspace_id=workspace_id,
        run_id=run_id,
        document_id=doc_row["id"],
        status="extracted",
        schema_version=record.schema_version,
        payload=payload,
    )


def _fetch_feed_batches(
    feed_sources: list[dict[str, Any]],
    *,
    since: datetime | None,
    feed_adapter: FeedSourcePort,
) -> list[tuple[dict[str, Any], list[ResearchRecord]]]:
    batches: list[tuple[dict[str, Any], list[ResearchRecord]]] = []
    failures: list[tuple[Any, Exception]] = []
    attempted = 0
    for src in feed_sources:
        feed_url = src.get("feed_url")
        if not feed_url:
            continue
        attempted += 1
        try:
            batches.append((src, feed_adapter.fetch_feed(str(feed_url), since=since)))
        except Exception as exc:
            failures.append((src.get("domain"), exc))
            _LOG.warning("research feed source skipped (%s): %s", src.get("domain"), exc)
    if failures and len(failures) == attempted:
        domain, first = failures[0]
        msg = f"{domain}: {first}"  # several sources can share one feed host
        raise RuntimeError(msg) from first
    return batches


def _fetch_site_search_batches(  # noqa: PLR0913
    site_search_sources: list[dict[str, Any]],
    *,
    since: datetime | None,
    locale: str,
    market: str,
    news_search_adapter: NewsSearchPort,
) -> list[tuple[dict[str, Any], list[ResearchRecord]]]:
    batches: list[tuple[dict[str, Any], list[ResearchRecord]]] = []
    failures: list[Exception] = []
    attempted = 0
    since_date = since.date() if since is not None else None
    for src in site_search_sources:
        domain = str(src.get("domain") or "").strip().lower()
        if not domain:
            continue
        attempted += 1
        topics = [str(t).strip() for t in (src.get("topics") or []) if str(t).strip()]
        domain_query = f"site:{domain} {' '.join(topics)}".strip()
        try:
            found = news_search_adapter.search(
                domain_query, locale=locale, market=market, since=since_date
            )
            batches.append((src, found))
        except Exception as exc:
            failures.append(exc)
            _LOG.warning("research site search skipped (%s): %s", domain, exc)
    if failures and len(failures) == attempted:
        raise failures[0]
    return batches


def _fetch_batches_for_sources(  # noqa: PLR0913
    *,
    feed_sources: list[dict[str, Any]],
    site_search_sources: list[dict[str, Any]],
    since: datetime | None,
    locale: str,
    market: str,
    feed_adapter: FeedSourcePort,
    news_search_adapter: NewsSearchPort,
) -> list[tuple[dict[str, Any], list[ResearchRecord]]]:
    """Fetch per-source batches; a mode whose sources all fail raises (matches v0.3.0)."""
    feed_batches = _fetch_feed_batches(feed_sources, since=since, feed_adapter=feed_adapter)
    search_batches = _fetch_site_search_batches(
        site_search_sources,
        since=since,
        locale=locale,
        market=market,
        news_search_adapter=news_search_adapter,
    )
    return [*feed_batches, *search_batches]


def _next_unseen_item(
    items: list[ResearchRecord],
    offsets: list[int],
    idx: int,
    seen_canonicals: set[str],
) -> ResearchRecord | None:
    while offsets[idx] < len(items):
        candidate = items[offsets[idx]]
        offsets[idx] += 1
        canon = canonicalize_url(candidate.canonical_url or candidate.url)
        if canon not in seen_canonicals:
            seen_canonicals.add(canon)
            return candidate
    return None


def _interleave_round_robin_pass(  # noqa: PLR0913
    batches: list[tuple[dict[str, Any], list[ResearchRecord]]],
    *,
    selected: list[tuple[dict[str, Any], ResearchRecord]],
    offsets: list[int],
    taken_per_src: list[int],
    per_source_limit: int,
    max_total: int,
    seen_canonicals: set[str],
) -> None:
    made_progress = True
    while len(selected) < max_total and made_progress:
        made_progress = False
        for idx, (src, items) in enumerate(batches):
            if len(selected) >= max_total or taken_per_src[idx] >= per_source_limit:
                continue
            item = _next_unseen_item(items, offsets, idx, seen_canonicals)
            if item is not None:
                selected.append((src, item))
                taken_per_src[idx] += 1
                made_progress = True


def _interleave_source_batches(  # noqa: PLR0913
    batches: list[tuple[dict[str, Any], list[ResearchRecord]]],
    *,
    max_per_source: int,
    max_total: int,
    seen_canonicals: set[str],
    allow_backfill: bool = True,
) -> list[tuple[dict[str, Any], ResearchRecord]]:
    selected: list[tuple[dict[str, Any], ResearchRecord]] = []
    if max_total <= 0 or not batches:
        return selected
    offsets = [0] * len(batches)
    taken_per_src = [0] * len(batches)

    _interleave_round_robin_pass(
        batches,
        selected=selected,
        offsets=offsets,
        taken_per_src=taken_per_src,
        per_source_limit=max_per_source,
        max_total=max_total,
        seen_canonicals=seen_canonicals,
    )
    if allow_backfill and len(selected) < max_total:
        _interleave_round_robin_pass(
            batches,
            selected=selected,
            offsets=offsets,
            taken_per_src=taken_per_src,
            per_source_limit=max_total,
            max_total=max_total,
            seen_canonicals=seen_canonicals,
        )
    return selected


def _build_window_sequence(run: dict[str, Any], *, auto_widen: bool) -> list[int]:
    w_start: datetime | None = run.get("window_start")
    w_end: datetime | None = run.get("window_end")
    initial_days = (
        max(1, round((w_end - w_start).total_seconds() / 86400))
        if w_start is not None and w_end is not None
        else 7
    )
    if not auto_widen:
        return [initial_days]
    windows = [initial_days]
    for candidate in (14, 30):
        if candidate > initial_days:
            windows.append(candidate)
    return windows


def _collect_single_window(  # noqa: PLR0913
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    run_id: uuid.UUID,
    since: datetime | None,
    locale: str,
    market: str,
    feed_sources: list[dict[str, Any]],
    site_search_sources: list[dict[str, Any]],
    feed_adapter: FeedSourcePort,
    news_search_adapter: NewsSearchPort,
    extractor_adapter: ExtractorPort,
    llm_adapter: LLMPort | None,
    settings: _RunResearchSettings,
    seen_canonicals: set[str],
    remaining_cap: int,
) -> int:
    batches = _fetch_batches_for_sources(
        feed_sources=feed_sources,
        site_search_sources=site_search_sources,
        since=since,
        locale=locale,
        market=market,
        feed_adapter=feed_adapter,
        news_search_adapter=news_search_adapter,
    )
    non_empty_count = sum(1 for _src, items in batches if items)
    per_source_cap = compute_max_per_source(
        settings.candidate_themes_count,
        non_empty_count or 1,
        settings.max_per_source,
    )
    picked = _interleave_source_batches(
        batches,
        max_per_source=per_source_cap,
        max_total=remaining_cap,
        seen_canonicals=seen_canonicals,
        allow_backfill=settings.max_per_source is None,
    )
    for src, item in picked:
        if settings.profile.discovery_extract_mode == "snippet_only":
            _process_snippet_only_item(
                conn,
                workspace_id=workspace_id,
                run_id=run_id,
                source_row=src,
                item=item,
            )
        else:
            process_feed_item(
                conn,
                workspace_id=workspace_id,
                run_id=run_id,
                source_row=src,
                item=item,
                extractor_adapter=extractor_adapter,
                llm_adapter=llm_adapter,
            )
    return len(picked)


def collect(  # noqa: PLR0913
    conn: psycopg.Connection[Any],
    run: dict[str, Any],
    *,
    feed_adapter: FeedSourcePort,
    news_search_adapter: NewsSearchPort,
    extractor_adapter: ExtractorPort,
    llm_adapter: LLMPort | None = None,
    include_shared: bool = True,
) -> list[dict[str, Any]]:
    """Run bounded two-speed discovery with fair sampling and widening (F07, ADR-035)."""
    workspace_id = uuid.UUID(str(run["workspace_id"]))
    run_id = uuid.UUID(str(run["id"]))
    campaign_id = uuid.UUID(str(run["campaign_id"]))
    window_start: datetime | None = run.get("window_start")
    window_end: datetime = run.get("window_end") or datetime.now(UTC)

    campaign = db.get_campaign(conn, workspace_id=workspace_id, campaign_id=campaign_id)
    settings = _resolve_run_research_settings(conn, run, campaign)
    locale = str((campaign or {}).get("locale") or run.get("locale") or "pt-BR")
    market = str((campaign or {}).get("market") or run.get("market") or "BR")

    enabled_sources = [
        s
        for s in _list_pack_sources(conn, workspace_id=workspace_id, include_shared=include_shared)
        if s.get("enabled")
    ]
    if not enabled_sources:
        _warn_no_sources(conn, workspace_id)
    feed_sources = [s for s in enabled_sources if s.get("fetch_mode") == "feed"]
    site_search_sources = [s for s in enabled_sources if s.get("fetch_mode") == "site_search"]

    seen_canonicals: set[str] = set()
    windows = _build_window_sequence(run, auto_widen=settings.auto_widen_window)
    pool_cap = settings.profile.raw_pool_cap(settings.candidate_themes_count)
    processed = 0
    effective_window_days = windows[0]
    viable_records: list[dict[str, Any]] = []

    for idx, win_days in enumerate(windows):
        since_dt = (
            window_start
            if idx == 0 and window_start is not None
            else window_end - timedelta(days=win_days)
        )
        processed += _collect_single_window(
            conn,
            workspace_id=workspace_id,
            run_id=run_id,
            since=since_dt,
            locale=locale,
            market=market,
            feed_sources=feed_sources,
            site_search_sources=site_search_sources,
            feed_adapter=feed_adapter,
            news_search_adapter=news_search_adapter,
            extractor_adapter=extractor_adapter,
            llm_adapter=llm_adapter,
            settings=settings,
            seen_canonicals=seen_canonicals,
            remaining_cap=max(0, pool_cap - processed),
        )
        dedup(conn, run)
        effective_window_days = win_days
        all_records = db.list_research_records(conn, workspace_id=workspace_id, run_id=run_id)
        viable_records = [r for r in all_records if r.get("status") not in ("duplicate", "failed")]
        if len(viable_records) >= settings.candidate_themes_count or processed >= pool_cap:
            break

    events.emit(
        conn,
        workspace_id=workspace_id,
        event_type="run.discovery_summary",
        entity_type="run",
        entity_id=run_id,
        payload={
            "target_themes_count": settings.candidate_themes_count,
            "research_depth": settings.research_depth,
            "effective_window_days": effective_window_days,
            "auto_widened": effective_window_days > windows[0],
            "collected_count": len(viable_records),
            "partial_shortlist": False,
        },
        actor_user_id=run.get("created_by"),
    )
    return db.list_research_records(conn, workspace_id=workspace_id, run_id=run_id)


def dedup(
    conn: psycopg.Connection[Any],
    run: dict[str, Any],
    *,
    threshold: float = DEFAULT_TRIGRAM_THRESHOLD,
    window_days: int = DEDUP_WINDOW_DAYS,
) -> list[dict[str, Any]]:
    """Scan extracted records in the run and mark near-duplicates within the window (F08 AC2)."""
    workspace_id = uuid.UUID(str(run["workspace_id"]))
    run_id = uuid.UUID(str(run["id"]))
    records = db.list_research_records(conn, workspace_id=workspace_id, run_id=run_id)

    updated_records: list[dict[str, Any]] = []
    for rec in records:
        if rec.get("status") == "duplicate":
            updated_records.append(rec)
            continue
        record_id = uuid.UUID(str(rec["id"]))
        match = db.find_earlier_near_duplicate_record(
            conn,
            workspace_id=workspace_id,
            record_id=record_id,
            threshold=threshold,
            window_days=window_days,
        )
        if match is not None:
            dup_row = db.mark_research_record_duplicate(
                conn,
                workspace_id=workspace_id,
                record_id=record_id,
                duplicate_of=uuid.UUID(str(match["duplicate_of"])),
            )
            if dup_row is not None:
                updated_records.append(dup_row)
                continue
        updated_records.append(rec)

    return updated_records


def re_run_failed_record(  # noqa: PLR0913
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    record_id: uuid.UUID,
    extractor_adapter: ExtractorPort | None = None,
    llm_adapter: LLMPort | None = None,
) -> dict[str, Any] | None:
    """Re-run extraction for a single failed research record (F18 AC3)."""
    rec_row = db.get_research_record(conn, workspace_id=workspace_id, record_id=record_id)
    if not rec_row:
        return None

    run_id = uuid.UUID(str(rec_row["run_id"]))
    doc_id = uuid.UUID(str(rec_row["document_id"]))
    doc_row = db.get_document(conn, workspace_id=workspace_id, document_id=doc_id)
    if not doc_row:
        return None

    if doc_row.get("fetch_status") not in CITABLE_FETCH_STATUSES and extractor_adapter is not None:
        extracted = extractor_adapter.extract(doc_row["canonical_url"])
        item_stub = ResearchRecord(
            url=doc_row["url"],
            canonical_url=doc_row["canonical_url"],
            headline=doc_row["title"],
            summary=doc_row["title"],
            source=str(doc_row.get("site_name") or "Source"),
        )
        src_id = (
            uuid.UUID(str(doc_row["source_id"])) if doc_row.get("source_id") is not None else None
        )
        doc_row = _upsert_document_from_extracted(
            conn,
            workspace_id=workspace_id,
            source_id=src_id,
            item=item_stub,
            extracted=extracted,
        )

    if doc_row.get("fetch_status") not in CITABLE_FETCH_STATUSES:
        return db.upsert_research_record(
            conn,
            workspace_id=workspace_id,
            run_id=run_id,
            document_id=doc_id,
            status="failed",
            schema_version=1,
            payload={
                "error": f"Document fetch_status={doc_row.get('fetch_status')}",
                "url": doc_row["canonical_url"],
            },
        )

    source_name = "Re-run Source"
    source_role = "news"
    src_id = doc_row.get("source_id")
    if src_id is not None:
        src_row = db.get_source(conn, workspace_id=workspace_id, source_id=uuid.UUID(str(src_id)))
        if src_row:
            source_name = str(src_row.get("name", source_name))
            source_role = str(src_row.get("role", source_role))

    try:
        record = _run_llm_research_extraction(
            conn,
            workspace_id=workspace_id,
            run_id=run_id,
            doc_row=doc_row,
            source_name=source_name,
            source_role=source_role,
            llm_adapter=llm_adapter,
        )
    except llm.STOP_RUN_ERRORS:
        raise
    except Exception as exc:
        return db.upsert_research_record(
            conn,
            workspace_id=workspace_id,
            run_id=run_id,
            document_id=doc_id,
            status="failed",
            schema_version=1,
            payload={
                "error": str(exc),
                "url": doc_row["canonical_url"],
            },
        )

    return db.upsert_research_record(
        conn,
        workspace_id=workspace_id,
        run_id=run_id,
        document_id=doc_id,
        status="extracted",
        schema_version=record.schema_version,
        payload=record.model_dump(mode="json"),
    )
