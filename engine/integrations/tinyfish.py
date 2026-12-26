"""TinyFish search (TinySearch) and fetch (TinyFetch) plugins (M18-01, ADR-003, ADR-005)."""

from __future__ import annotations

import json
import os
import time
import uuid
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any
from urllib.parse import urlencode, urlsplit

import psycopg
from pydantic import BaseModel, ConfigDict, Field, SecretStr

from engine import db
from engine.config import get_user_agent
from engine.contracts import ResearchRecord
from engine.integrations.registry import UnsupportedLocale
from engine.integrations.trafilatura_extractor import (
    TrafilaturaExtractor,
    build_status_record,
    check_robots_allowed,
)
from engine.research import canonicalize_url, resolve_date_status
from engine.safe_http import SafeResponse, safe_request, validate_safe_url

TINYFISH_LOCALE_MAP: dict[tuple[str, str], tuple[str, str]] = {
    ("pt-BR", "br"): ("BR", "pt"),
    ("en-US", "us"): ("US", "en"),
}
MAX_QUERY_CHARS = 2000
MAX_RETRY_WAIT_SECONDS = 10.0
TRANSIENT_STATUSES = (429, 503)


class TinyFishError(RuntimeError):
    """TinyFish API error with a message that never carries the API key."""


def map_tinyfish_locale(locale: str, market: str) -> tuple[str, str]:
    """Map campaign (locale, market) to TinySearch (location, language)."""
    mapped = TINYFISH_LOCALE_MAP.get((locale.strip(), market.strip().lower()))
    if mapped is not None:
        return mapped
    if locale.strip() not in ("pt-BR", "en-US"):
        raise UnsupportedLocale("tinyfish", locale)
    raise UnsupportedLocale("tinyfish", locale, market)


def _env_key() -> SecretStr:
    return SecretStr(os.environ.get("TINYFISH_API_KEY", ""))


def _raw_key(api_key: SecretStr | None) -> str:
    raw = api_key.get_secret_value().strip() if api_key is not None else ""
    if not raw:
        msg = "TinyFish API key is not configured (set it in Connected Apps or TINYFISH_API_KEY)"
        raise ValueError(msg)
    return raw


def _error_details(resp: SafeResponse) -> dict[str, Any]:
    try:
        payload = json.loads(resp.text)
    except ValueError:
        return {}
    error = payload.get("error") if isinstance(payload, dict) else None
    if not isinstance(error, dict):
        return {}
    details = error.get("details")
    return details if isinstance(details, dict) else {}


def _is_retryable(resp: SafeResponse) -> bool:
    if resp.status_code not in TRANSIENT_STATUSES:
        return False
    return _error_details(resp).get("reason") != "free_allowance_exhausted"


def _raise_for_status(resp: SafeResponse) -> None:
    status = resp.status_code
    if status < 400:
        return
    if status == 401:
        msg = "TinyFish API key is invalid or missing (HTTP 401)"
    elif status == 402:
        msg = "TinyFish wallet has no credits (HTTP 402)"
    elif status == 429 and _error_details(resp).get("reason") == "free_allowance_exhausted":
        msg = "TinyFish daily free allowance is used up (HTTP 429); it resets at 00:00 UTC"
    else:
        msg = f"TinyFish API request failed with HTTP {status}"
    raise TinyFishError(msg)


def _retry_wait(resp: SafeResponse) -> float:
    raw = resp.headers.get("Retry-After") or resp.headers.get("retry-after") or "1"
    try:
        return min(max(float(raw), 0.0), MAX_RETRY_WAIT_SECONDS)
    except ValueError:
        return 1.0


def _tinyfish_request(method: str, url: str, **kwargs: Any) -> tuple[SafeResponse, int]:
    """Send one request, retry once on 429/503 (not on an exhausted daily allowance)."""
    start = time.perf_counter()
    resp = safe_request(method, url, **kwargs)
    if _is_retryable(resp):
        time.sleep(_retry_wait(resp))
        resp = safe_request(method, url, **kwargs)
    _raise_for_status(resp)
    return resp, int((time.perf_counter() - start) * 1000)


def _parse_date(raw: Any) -> datetime | None:
    text = str(raw or "").strip()
    if not text:
        return None
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed.astimezone(UTC) if parsed.tzinfo else parsed.replace(tzinfo=UTC)


def _result_to_record(item: dict[str, Any], since: date | None) -> ResearchRecord | None:
    raw_url = str(item.get("url") or "").strip()
    if not raw_url:
        return None
    resolved_dt, date_status = resolve_date_status(_parse_date(item.get("date")), url=raw_url)
    if since is not None and resolved_dt is not None and resolved_dt.date() < since:
        return None
    canonical = canonicalize_url(raw_url)
    title = str(item.get("title") or canonical).strip()
    source = item.get("publisher") or item.get("site_name") or urlsplit(canonical).hostname
    return ResearchRecord(
        headline=title,
        source=str(source or "tinyfish").strip(),
        url=raw_url,
        canonical_url=canonical,
        published_at=resolved_dt,
        event_date=resolved_dt.date() if resolved_dt else since,
        summary=str(item.get("snippet") or title).strip(),
        source_type="news",
        verification_status=date_status,
    )


class _TinyFishSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")
    unit_cost_usd: Decimal = Field(default=Decimal("0"), ge=Decimal("0"))
    base_url: str
    api_key: SecretStr | None = Field(default_factory=_env_key)


class _TinyFishPlugin[S: _TinyFishSettings]:
    """Shared key handling, health check and usage-ledger accounting."""

    SUPPORTED_LOCALES: tuple[str, ...] = ("pt-BR", "en-US")
    required_secrets: tuple[str, ...] = ("api_key",)
    header_secrets: tuple[str, ...] = ("api_key",)
    settings: S

    def __init__(
        self,
        settings: S | None = None,
        *,
        conn: psycopg.Connection[Any] | None = None,
        workspace_id: uuid.UUID | None = None,
        run_id: uuid.UUID | None = None,
        stage: str = "research",
    ) -> None:
        self.settings = settings if settings is not None else self._default_settings()
        self._conn = conn
        self._workspace_id = workspace_id
        self._run_id = run_id
        self._stage = stage

    def _default_settings(self) -> S:  # pragma: no cover - subclasses override
        raise NotImplementedError

    def healthcheck(self) -> None:
        """Verify the TinyFish API key and endpoint URL safety."""
        _raw_key(self.settings.api_key)
        validate_safe_url(self.settings.base_url)

    def _headers(self) -> dict[str, str]:
        return {"Accept": "application/json", "X-API-Key": _raw_key(self.settings.api_key)}

    def _record(  # noqa: PLR0913
        self,
        *,
        model: str,
        latency_ms: int,
        conn: psycopg.Connection[Any] | None = None,
        workspace_id: uuid.UUID | None = None,
        run_id: uuid.UUID | None = None,
        stage: str | None = None,
    ) -> None:
        active_conn = conn if conn is not None else self._conn
        active_ws = workspace_id if workspace_id is not None else self._workspace_id
        if active_conn is None or active_ws is None:
            return
        db.record_usage(
            active_conn,
            workspace_id=active_ws,
            run_id=run_id if run_id is not None else self._run_id,
            stage=stage or self._stage,
            kind="api",
            vendor="tinyfish",
            model=model,
            units=Decimal("1.000"),
            cost_usd=self.settings.unit_cost_usd,
            latency_ms=latency_ms,
        )


class TinyFishSearchSettings(_TinyFishSettings):
    base_url: str = "https://api.search.tinyfish.ai"
    timeout_seconds: float = Field(default=15.0, gt=0.0, le=60.0)


class TinyFishFetchSettings(_TinyFishSettings):
    base_url: str = "https://api.fetch.tinyfish.ai"
    # TinyFetch: 110 s per URL, 120 s CDN ceiling; docs ask clients for >= 150 s.
    timeout_seconds: float = Field(default=150.0, ge=150.0, le=300.0)
    ttl_seconds: int = Field(default=86400, ge=0)
    respect_robots_txt: bool = True
    user_agent: str = Field(default_factory=get_user_agent)


class TinyFishNewsSearch(_TinyFishPlugin[TinyFishSearchSettings]):
    """NewsSearchPort plugin querying TinySearch, with usage-ledger cost accounting."""

    Settings = TinyFishSearchSettings

    def _default_settings(self) -> TinyFishSearchSettings:
        return TinyFishSearchSettings()

    def _build_url(
        self, query: str, locale: str, market: str, since: date | None, domain: str
    ) -> str:
        location, language = map_tinyfish_locale(locale, market)
        params: dict[str, str] = {"query": query[:MAX_QUERY_CHARS], "location": location}
        params["language"] = language
        params["domain_type"] = "web" if domain else "news"
        if domain:
            params["include_domains"] = domain
        if since is not None:
            params["after_date"] = since.isoformat()
        return f"{self.settings.base_url}?{urlencode(params)}"

    def search(  # noqa: PLR0913
        self,
        query: str,
        locale: str,
        market: str,
        since: date | None = None,
        *,
        domain: str | None = None,
        conn: psycopg.Connection[Any] | None = None,
        workspace_id: uuid.UUID | None = None,
        run_id: uuid.UUID | None = None,
        stage: str | None = None,
    ) -> list[ResearchRecord]:
        """Run one TinySearch query (site-scoped when `domain` is set) and return records."""
        clean_domain = (domain or "").strip().lower()
        clean_query = query.strip() or clean_domain
        if not clean_query:
            msg = "TinyFish search query must not be empty"
            raise ValueError(msg)
        url = self._build_url(clean_query, locale, market, since, clean_domain)
        resp, latency_ms = _tinyfish_request(
            "GET", url, timeout=self.settings.timeout_seconds, headers=self._headers()
        )
        self._record(
            model="tinysearch",
            latency_ms=latency_ms,
            conn=conn,
            workspace_id=workspace_id,
            run_id=run_id,
            stage=stage,
        )
        payload = json.loads(resp.text)
        items = payload.get("results", []) if isinstance(payload, dict) else []
        records = [_result_to_record(i, since) for i in items if isinstance(i, dict)]
        return [r for r in records if r is not None]


class TinyFishFetchExtractor(_TinyFishPlugin[TinyFishFetchSettings]):
    """ExtractorPort plugin reading a page's main text as markdown through TinyFetch."""

    Settings = TinyFishFetchSettings

    def _default_settings(self) -> TinyFishFetchSettings:
        return TinyFishFetchSettings()

    def extract(self, url: str, html: str | None = None) -> ResearchRecord:
        """Fetch `url` through TinyFetch; parse given `html` locally at no cost."""
        if html is not None:
            return TrafilaturaExtractor().extract(url, html=html)
        canonical = canonicalize_url(url)
        host = (urlsplit(canonical).hostname or "unknown").lower()
        if self.settings.respect_robots_txt and not check_robots_allowed(
            url, user_agent=self.settings.user_agent, timeout=15.0
        ):
            return build_status_record(
                url=url,
                canonical=canonical,
                source_name=host,
                headline=canonical,
                fetch_status="blocked",
                http_status=None,
            )
        body = {"urls": [url], "format": "markdown", "ttl": self.settings.ttl_seconds}
        resp, latency_ms = _tinyfish_request(
            "POST",
            self.settings.base_url,
            timeout=self.settings.timeout_seconds,
            headers=self._headers(),
            json_data=body,
        )
        self._record(model="tinyfetch", latency_ms=latency_ms)
        payload = json.loads(resp.text)
        results = [r for r in payload.get("results") or [] if isinstance(r, dict)]
        if not results or not str(results[0].get("text") or "").strip():
            errors = [e for e in payload.get("errors") or [] if isinstance(e, dict)]
            code = str(errors[0].get("error")) if errors else "extraction_failed"
            return build_status_record(
                url=url,
                canonical=canonical,
                source_name=host,
                headline=canonical,
                fetch_status=code,
                http_status=errors[0].get("status") if errors else None,
            )
        return _page_to_record(url, results[0], host)


def _page_to_record(url: str, page: dict[str, Any], host: str) -> ResearchRecord:
    canonical = canonicalize_url(str(page.get("final_url") or url))
    text = str(page["text"]).strip()
    resolved_dt, date_status = resolve_date_status(
        _parse_date(page.get("published_date")), url=canonical
    )
    return ResearchRecord(
        headline=str(page.get("title") or canonical).strip(),
        source=host,
        url=url,
        canonical_url=canonical,
        published_at=resolved_dt,
        event_date=resolved_dt.date() if resolved_dt else None,
        summary=text[:500],
        source_type="news",
        verification_status=date_status,
        raw={
            "fetch_status": "ok",
            "http_status": 200,
            "extracted_text": text,
            "author": page.get("author"),
            "site_name": host,
            "outbound_links": [],
            "date_status": date_status,
        },
    )
