"""TinyFish Search and Fetch plugins (M18-01)."""

from __future__ import annotations

from datetime import date

from pydantic import BaseModel, ConfigDict, SecretStr

from engine.contracts import ResearchRecord


class TinyFishError(RuntimeError):
    """TinyFish account or API failure that a retry cannot fix."""


class _TinyFishSettings(BaseModel):
    model_config = ConfigDict(extra="allow")
    api_key: SecretStr = SecretStr("")


class TinyFishNewsSearch:
    """News and site search through the TinyFish Search API."""

    Settings = _TinyFishSettings

    def __init__(self, settings: _TinyFishSettings | None = None) -> None:
        del settings

    def healthcheck(self) -> None:
        """Verify the API key is configured."""
        raise NotImplementedError

    def search(  # noqa: PLR0913
        self,
        query: str,
        locale: str,
        market: str,
        since: date | None = None,
        *,
        domain: str | None = None,
    ) -> list[ResearchRecord]:
        """Search TinyFish and map results to research records."""
        raise NotImplementedError


class TinyFishFetchExtractor:
    """Page fetch and main-text extraction through the TinyFish Fetch API."""

    Settings = _TinyFishSettings

    def __init__(self, settings: _TinyFishSettings | None = None) -> None:
        del settings

    def healthcheck(self) -> None:
        """Verify the API key is configured."""
        raise NotImplementedError

    def extract(self, url: str, html: str | None = None) -> ResearchRecord:
        """Fetch a page and return its main text as a research record."""
        raise NotImplementedError
