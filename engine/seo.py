"""SEO and keyword research module (F11, M3-01, ADR-004, ADR-005, ADR-015).

Provides:
- `normalize_keyword`: idempotent, lowercased, unaccented, trimmed string normalization.
- `extract_seed_terms`: extracts target keyword terms from an opportunity candidate.
- `keywords_for`: resolves keyword metrics using 30-day cache before invoking provider.
"""

from __future__ import annotations

import hashlib
import unicodedata
from functools import cache
from typing import TYPE_CHECKING, Any

from engine import db
from engine.contracts import KeywordData, Opportunity
from engine.integrations.dataforseo import DataForSEOKeywordProvider
from engine.integrations.fakes import FakeKeywordProvider
from engine.integrations.ports import KeywordProviderPort
from engine.integrations.registry import discover_plugins

if TYPE_CHECKING:
    import uuid

    import psycopg

__all__ = [
    "extract_seed_terms",
    "keywords_for",
    "normalize_keyword",
    "provider_name_for",
]


@cache
def _plugin_names() -> dict[type[Any], str]:
    plugins = discover_plugins("keyword_provider")["keyword_provider"]
    return {plugin_cls: name for name, plugin_cls in plugins.items()}


def _endpoint_suffix(provider: KeywordProviderPort) -> str:
    """Return a hash of a non-default `base_url`: the cache is shared by every workspace."""
    base_url = getattr(getattr(provider, "settings", None), "base_url", None)
    settings_cls = getattr(type(provider), "Settings", None)
    field = settings_cls.model_fields.get("base_url") if settings_cls is not None else None
    if not isinstance(base_url, str) or field is None or base_url == field.default:
        return ""
    return "@" + hashlib.sha256(base_url.encode("utf-8")).hexdigest()[:32]


def provider_name_for(provider: KeywordProviderPort) -> str:
    """Name a provider for the cache key: plugin name (or lowercased class name) + endpoint hash.

    A workspace admin can point a plugin at any host. Results from a custom endpoint get their
    own key, so they never reach another workspace's brief through the shared `keyword_cache`.
    """
    if isinstance(provider, FakeKeywordProvider):
        return "fake"
    name = _plugin_names().get(type(provider), type(provider).__name__.lower())
    return name + _endpoint_suffix(provider)


def normalize_keyword(term: str) -> str:
    """Normalize a keyword: trimmed, lowercased, unaccented, collapsed whitespace (idempotent)."""
    if not term:
        return ""
    # NFKD decomposes unicode characters (including math/compatibility symbols to base characters)
    # One character at a time: on a long run of accents the time grows with the square.
    nfkd = "".join(unicodedata.normalize("NFKD", ch) for ch in term.strip())
    # Strip combining marks (accents, tildes, cedillas, etc.)
    unaccented = "".join(ch for ch in nfkd if not unicodedata.combining(ch))
    # Lowercase after decomposition to ensure idempotent normalization
    lowered = unaccented.lower()
    return " ".join(lowered.split())


def _clean_terms(terms: list[Any]) -> list[str]:
    return [str(t).strip() for t in terms if str(t).strip()]


def _extract_from_dict(opp: dict[str, Any]) -> list[str]:
    for key in ("seed_terms", "keywords"):
        val = opp.get(key)
        if isinstance(val, list):
            return _clean_terms(val)
    title = str(opp.get("title", "")).strip()
    angle = str(opp.get("angle", "")).strip()
    return [t for t in (title, angle) if t]


def extract_seed_terms(opportunity: Opportunity | dict[str, Any] | list[str] | str) -> list[str]:
    """Extract candidate keyword search terms from opportunity or terms argument."""
    if isinstance(opportunity, str):
        cleaned = opportunity.strip()
        return [cleaned] if cleaned else []
    if isinstance(opportunity, list):
        return _clean_terms(opportunity)
    if isinstance(opportunity, dict):
        return _extract_from_dict(opportunity)
    if hasattr(opportunity, "title"):
        title = str(getattr(opportunity, "title", "")).strip()
        angle = str(getattr(opportunity, "angle", "")).strip()
        return [t for t in (title, angle) if t]
    return []


def _resolve_provider(
    provider: KeywordProviderPort | None,
    provider_name: str,
) -> KeywordProviderPort:
    if provider is not None:
        return provider
    if provider_name == "fake":
        return FakeKeywordProvider()
    return DataForSEOKeywordProvider()


def _cache_name(provider: KeywordProviderPort | None, provider_name: str | None) -> str:
    """Key the cache (shared by all workspaces) by the provider that makes the data."""
    if provider_name is not None:
        return provider_name
    return "dataforseo" if provider is None else provider_name_for(provider)


def _private_cache(
    provider: KeywordProviderPort | None,
    provider_name: str,
    conn: psycopg.Connection[Any] | None,
    workspace_id: uuid.UUID | None,
) -> tuple[str, psycopg.Connection[Any] | None]:
    """Key a provider that reads one workspace's private data (`cache_scope`) by that workspace.

    `keyword_cache` has no `workspace_id`. Without a workspace such a provider gets no cache.
    """
    scope = getattr(provider, "cache_scope", None)
    if scope is None:
        return provider_name, conn
    if conn is None or workspace_id is None:
        return provider_name, None
    raw = f"{workspace_id}|{scope(conn, workspace_id)}"
    digest = hashlib.sha256(raw.encode("utf-8")).hexdigest()[:32]
    return f"{provider_name.split('@')[0]}@{digest}", conn


def keywords_for(  # noqa: PLR0913
    opportunity: Opportunity | dict[str, Any] | list[str] | str,
    *,
    conn: psycopg.Connection[Any] | None = None,
    workspace_id: uuid.UUID | None = None,
    run_id: uuid.UUID | None = None,
    locale: str = "pt-BR",
    market: str = "br",
    provider: KeywordProviderPort | None = None,
    provider_name: str | None = None,
    max_age_days: int = 30,
) -> list[KeywordData]:
    """Retrieve search metrics for an opportunity, checking 30-day cache first (F11 AC1-AC4)."""
    raw_terms = extract_seed_terms(opportunity)
    if not raw_terms:
        return []
    provider_name, cache_conn = _private_cache(
        provider, _cache_name(provider, provider_name), conn, workspace_id
    )

    norm_map = {term: normalize_keyword(term) for term in raw_terms}
    unique_norms = list(dict.fromkeys(norm_map.values()))

    cached_data: dict[str, dict[str, Any]] = {}
    if cache_conn is not None:
        cached_data = db.get_fresh_keywords_from_cache(
            cache_conn,
            provider=provider_name,
            locale=locale,
            market=market,
            normalized_keywords=unique_norms,
            max_age_days=max_age_days,
        )

    # Determine terms needing live provider lookup
    terms_to_fetch = [term for term in raw_terms if norm_map[term] not in cached_data]

    if terms_to_fetch:
        active_provider = _resolve_provider(provider, provider_name)
        fetched = active_provider.lookup(
            terms_to_fetch,
            locale=locale,
            market=market,
            conn=conn,
            workspace_id=workspace_id,
            run_id=run_id,
        )

        to_upsert: list[dict[str, Any]] = []
        for kw_item in fetched:
            kw_norm = normalize_keyword(kw_item.keyword)
            kw_dict = kw_item.model_dump()
            cached_data[kw_norm] = kw_dict
            if kw_item.cacheable:
                to_upsert.append({"keyword_norm": kw_norm, "data": kw_dict})

        if cache_conn is not None and to_upsert:
            db.upsert_keyword_cache(
                cache_conn,
                provider=provider_name,
                locale=locale,
                market=market,
                keywords_data=to_upsert,
            )

    # Reconstruct output preserving original term order and requested casing
    output: list[KeywordData] = []
    for term in raw_terms:
        norm = norm_map[term]
        data = cached_data.get(norm)
        if data is not None:
            kw_dict = dict(data)
            kw_dict["keyword"] = term
            output.append(KeywordData(**kw_dict))
        else:
            output.append(
                KeywordData(
                    keyword=term,
                    search_volume=0,
                    difficulty=0.0,
                    cpc_usd=0.0,
                    intent="informational",
                    is_estimate=True,
                )
            )
    return output
