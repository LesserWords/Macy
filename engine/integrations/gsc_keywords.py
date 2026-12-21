"""Search Console keyword provider: real impressions as the demand signal (ADR-049, #195)."""

from __future__ import annotations

import uuid
from typing import Any

import psycopg
from pydantic import BaseModel, ConfigDict

from engine.contracts import KeywordData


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
        """Name the data this provider reads, so the cache key never crosses workspaces."""
        return ""

    def lookup(
        self,
        terms: list[str],
        locale: str,
        market: str,
        **kwargs: Any,
    ) -> list[KeywordData]:
        """Return impressions of the last 28 days per term; no rows means no data."""
        _ = self.cache_scope  # stub, replaced in the green commit
        return [KeywordData(keyword=term, is_estimate=True) for term in terms]
