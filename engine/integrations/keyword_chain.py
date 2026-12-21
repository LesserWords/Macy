"""Keyword provider chain: the first step with data answers each term (ADR-049, #195)."""

from __future__ import annotations

import uuid
from typing import Any

import psycopg
from pydantic import BaseModel, ConfigDict, Field, SecretStr, field_validator

from engine.contracts import KeywordData
from engine.integrations.gsc import GSCAuthError
from engine.integrations.gsc_keywords import GSCKeywordProvider
from engine.integrations.ports import KeywordProviderPort
from engine.integrations.registry import discover_plugins, get_plugin
from engine.safe_http import SafeHTTPError

DEFAULT_PROVIDERS = ["gsc", "autocomplete", "dataforseo"]


def _has_data(row: KeywordData) -> bool:
    """A real number, or suggested phrases (autocomplete): anything but an empty estimate."""
    return not row.is_estimate or bool(row.related_queries)


class ChainKeywordProvider:
    """KeywordProviderPort adapter that tries other keyword providers in order."""

    # The DataForSEO step is optional: a chain without its credentials is complete.
    required_secrets: tuple[str, ...] = ()

    class Settings(BaseModel):
        model_config = ConfigDict(extra="forbid")
        providers: list[str] = Field(default_factory=lambda: list(DEFAULT_PROVIDERS))
        dataforseo_login: str = ""
        dataforseo_password: SecretStr = Field(
            default_factory=lambda: SecretStr(""),
            description="DataForSEO API password for the dataforseo step",
        )

        @field_validator("providers")
        @classmethod
        def _check_providers(cls, names: list[str]) -> list[str]:
            known = set(discover_plugins("keyword_provider")["keyword_provider"]) - {"chain"}
            unknown = [n for n in names if n not in known]
            if not names or unknown or len(set(names)) != len(names):
                msg = f"providers must be a non-empty list of distinct names from {sorted(known)}"
                raise ValueError(msg)
            return names

    settings: Settings

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or self.Settings()

    def healthcheck(self) -> None:
        """Check nothing: each step reports its own failure at lookup."""

    def cache_scope(self, conn: psycopg.Connection[Any], workspace_id: uuid.UUID) -> str:
        """Name the site and the steps, so the cache key never crosses workspaces."""
        site = GSCKeywordProvider().cache_scope(conn, workspace_id)
        return f"{site}|{','.join(self.settings.providers)}"

    def _step(self, name: str) -> KeywordProviderPort | None:
        plugin_cls = get_plugin("keyword_provider", name)
        if name != "dataforseo":
            return plugin_cls()  # type: ignore[no-any-return]
        login = self.settings.dataforseo_login.strip()
        password = self.settings.dataforseo_password.get_secret_value().strip()
        if not login or not password:
            return None  # never fall back to the operator's environment keys
        return plugin_cls(  # type: ignore[no-any-return]
            plugin_cls.Settings(api_login=login, api_password=SecretStr(password))
        )

    def lookup(
        self,
        terms: list[str],
        locale: str,
        market: str,
        **kwargs: Any,
    ) -> list[KeywordData]:
        """Return the first step's data for each term; each step sees only the open terms."""
        answers: dict[str, KeywordData] = {}
        pending = list(dict.fromkeys(terms))
        for name in self.settings.providers:
            step = self._step(name) if pending else None
            if step is None:
                continue
            try:
                rows = step.lookup(pending, locale, market, **kwargs)
            except (ValueError, SafeHTTPError, OSError, GSCAuthError):
                continue
            answers.update({row.keyword: row for row in rows})
            pending = [t for t in pending if t not in answers or not _has_data(answers[t])]
        return [
            answers.get(term) or KeywordData(keyword=term, is_estimate=True, cacheable=False)
            for term in terms
        ]
