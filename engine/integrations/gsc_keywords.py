"""Search Console keyword provider: real impressions as the demand signal (ADR-049, #195).

Impressions are not search volume: they count how often the workspace's own site showed up for
queries that contain the term in the last 28 days. `difficulty` and `cpc_usd` stay `0.0`.
"""

from __future__ import annotations

import logging
import uuid
from datetime import date, timedelta
from typing import Any

import psycopg
from pydantic import BaseModel, ConfigDict

from engine import capabilities, db
from engine.contracts import KeywordData
from engine.integrations.autocomplete_keywords import MAX_PHRASES, _clean_phrase, _infer_intent
from engine.integrations.gsc import GSCAnalyticsSource, GSCAuthError, GSCQueryError
from engine.integrations.registry import IntegrationMissing, UnsupportedLocale
from engine.safe_http import SafeHTTPError

GSC_COUNTRY_MAP: dict[tuple[str, str], str] = {
    ("pt-BR", "br"): "bra",
    ("en-US", "us"): "usa",
}
WINDOW_DAYS = 28
ROW_LIMIT = 25
_log = logging.getLogger(__name__)


def map_gsc_country(locale: str, market: str) -> str:
    """Map campaign (locale, market) to the Search Console `country` filter value."""
    mapped = GSC_COUNTRY_MAP.get((locale.strip(), market.strip().lower()))
    if mapped is not None:
        return mapped
    if locale.strip() not in ("pt-BR", "en-US"):
        raise UnsupportedLocale("gsc", locale)
    raise UnsupportedLocale("gsc", locale, market)


def _no_data(term: str) -> KeywordData:
    return KeywordData(keyword=term, is_estimate=True, source="gsc")


def _impressions(item: dict[str, Any]) -> int:
    return int(item.get("impressions") or 0)


def _query_of(item: dict[str, Any]) -> object:
    keys = item.get("keys")
    return keys[0] if isinstance(keys, list) and keys else None


def _row_to_keyword_data(term: str, rows: list[dict[str, Any]]) -> KeywordData:
    if not rows:
        return _no_data(term)
    ranked = sorted(rows, key=_impressions, reverse=True)
    cleaned = (_clean_phrase(_query_of(item)) for item in ranked)
    related = list(dict.fromkeys(p for p in cleaned if p is not None))[:MAX_PHRASES]
    return KeywordData(
        keyword=term,
        search_volume=sum(_impressions(item) for item in rows),
        intent=_infer_intent(term, related),
        is_estimate=False,
        related_queries=related,
        source="gsc",
    )


class GSCKeywordProvider:
    """KeywordProviderPort adapter over the workspace's own Search Console data."""

    class Settings(BaseModel):
        model_config = ConfigDict(extra="forbid")

    settings: Settings

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or self.Settings()

    def healthcheck(self) -> None:
        """Hold no secret and open no connection: the analytics_source integration owns auth."""

    def cache_scope(self, conn: psycopg.Connection[Any], workspace_id: uuid.UUID) -> str:
        """Name the site this provider reads, so the cache key never crosses workspaces."""
        row = db.get_workspace_integration(conn, workspace_id=workspace_id, port="analytics_source")
        if row is None or row.get("plugin") != "gsc":
            return ""
        return str((row.get("settings") or {}).get("site_url", ""))

    def available(
        self, conn: psycopg.Connection[Any] | None, workspace_id: uuid.UUID | None
    ) -> bool:
        """True when the workspace has configured Search Console access and route-monitors on."""
        return _workspace_source(conn, workspace_id) is not None

    def lookup(  # noqa: PLR0913
        self,
        terms: list[str],
        locale: str,
        market: str,
        *,
        conn: psycopg.Connection[Any] | None = None,
        workspace_id: uuid.UUID | None = None,
        **kwargs: Any,
    ) -> list[KeywordData]:
        """Return impressions of the last 28 days per term; no rows means no data."""
        country = map_gsc_country(locale, market)
        _ = kwargs
        source = _workspace_source(conn, workspace_id)
        if source is None or conn is None or workspace_id is None:
            return _unavailable(terms)
        end = date.today()
        start = end - timedelta(days=WINDOW_DAYS - 1)
        results: list[KeywordData] = []
        for term in terms:
            filters = [
                {"dimension": "query", "operator": "contains", "expression": term.strip()},
                {"dimension": "country", "operator": "equals", "expression": country},
            ]
            try:
                rows = source.query_search_analytics(
                    start,
                    end,
                    dimensions=["query"],
                    row_limit=ROW_LIMIT,
                    filters=filters,
                    strict=True,
                    conn=conn,
                    workspace_id=workspace_id,
                )
            except (GSCAuthError, GSCQueryError, SafeHTTPError, OSError) as exc:
                # Class only: a message can carry response text or credentials.
                _log.warning(
                    "keyword step gsc failed (%s); no data for its terms", type(exc).__name__
                )
                return _unavailable(terms)
            results.append(_row_to_keyword_data(term, rows))
        return results


def _unavailable(terms: list[str]) -> list[KeywordData]:
    """No Search Console access: no data for any term, and the answer is not worth caching."""
    return [_no_data(term).model_copy(update={"cacheable": False}) for term in terms]


def _workspace_source(
    conn: psycopg.Connection[Any] | None, workspace_id: uuid.UUID | None
) -> GSCAnalyticsSource | None:
    if conn is None or workspace_id is None or not _route_monitors_on(conn, workspace_id):
        return None
    try:
        source = GSCAnalyticsSource.from_workspace_integration(conn, workspace_id=workspace_id)
    except IntegrationMissing:
        return None
    return source if source.is_configured() else None


def _route_monitors_on(conn: psycopg.Connection[Any], workspace_id: uuid.UUID) -> bool:
    """Search Console belongs to the `route-monitors` capability: off means off (ADR-042)."""
    config = db.get_workspace_config(conn, workspace_id=workspace_id) or {}
    raw = config.get("enabled_capabilities")
    enabled = capabilities.normalize_enabled_capabilities(raw if isinstance(raw, list) else None)
    return "route-monitors" in enabled
