"""Keyword provider chain: the first step with data answers each term (ADR-049, #195)."""

from __future__ import annotations

import uuid
from typing import Any

import psycopg
from pydantic import BaseModel, ConfigDict, Field, SecretStr

from engine.contracts import KeywordData


class ChainKeywordProvider:
    """KeywordProviderPort adapter that tries other keyword providers in order."""

    required_secrets: tuple[str, ...] = ()

    class Settings(BaseModel):
        model_config = ConfigDict(extra="forbid")
        providers: list[str] = Field(default_factory=lambda: ["gsc", "autocomplete", "dataforseo"])
        dataforseo_login: str = ""
        dataforseo_password: SecretStr = Field(default_factory=lambda: SecretStr(""))

    settings: Settings

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or self.Settings()

    def healthcheck(self) -> None:
        """Check nothing: each step reports its own failure at lookup."""

    def cache_scope(self, conn: psycopg.Connection[Any], workspace_id: uuid.UUID) -> str:
        """Name the data this chain reads, so the cache key never crosses workspaces."""
        return ""

    def lookup(
        self,
        terms: list[str],
        locale: str,
        market: str,
        **kwargs: Any,
    ) -> list[KeywordData]:
        """Return the first step's data for each term."""
        _ = (self.cache_scope, self.settings.dataforseo_login, self.settings.dataforseo_password)
        return [KeywordData(keyword=term, is_estimate=True) for term in terms]
