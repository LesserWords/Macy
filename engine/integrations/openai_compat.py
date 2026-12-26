"""Universal OpenAI-compatible and local Ollama LLM plugins implementing LLMPort (ADR-031)."""

from __future__ import annotations

import contextlib
import ipaddress
import os
from collections.abc import Callable, Iterable
from decimal import Decimal
from typing import Any, ClassVar
from urllib.parse import urlsplit

import httpcore2
import httpx2
import instructor
from openai import OpenAI
from openai.types.chat import ChatCompletionMessageParam
from pydantic import BaseModel, ConfigDict, Field, SecretStr

from engine.integrations.credentials import sendable_key
from engine.integrations.registry import IntegrationMisconfigured
from engine.safe_http import (
    is_forbidden_llm_ip,
    is_local_ip,
    is_loopback_ip,
    lookup_host,
    origin_only,
)

_METADATA_HOSTNAMES = frozenset({"metadata.google.internal", "metadata"})
_ADDRESS_REFUSED = (
    "Unsafe or invalid http/https URL: the AI app address has no http:// or https://, a malformed "
    "host or port, or an '@' after the host name. An admin must save the app again with a "
    "corrected address (write '@' as '%40')."
)


def validate_llm_base_url(url: str) -> str:
    """Validate HTTP(S) LLM endpoint URL, allowing local/LAN hosts while blocking cloud metadata."""
    clean = url.strip()
    origin = origin_only(clean)
    host = (urlsplit(origin).hostname or "").lower() if "://" in origin else ""
    if not host:
        raise IntegrationMisconfigured(_ADDRESS_REFUSED)

    if host in _METADATA_HOSTNAMES:
        msg = f"Unsafe metadata host is forbidden: {host}"
        raise ValueError(msg)

    try:
        ip_obj = ipaddress.ip_address(host)
    except ValueError:
        ip_obj = None

    if ip_obj is not None and is_forbidden_llm_ip(str(ip_obj)):
        msg = f"Unsafe link-local/unspecified IP is forbidden: {host}"
        raise ValueError(msg)

    return clean


def require_local_llm_url(url: str, *, free_local: bool = True) -> str:
    """Accept only an endpoint whose every address is loopback, RFC 1918 or IPv6 ULA (ADR-047).

    Runs after `validate_llm_base_url`. `is_local_ip` never accepts link-local, metadata or
    unspecified addresses, so a paid public API cannot pass as a local one. Without
    `free_local` a private (LAN) address is refused: the call would fail as unpriced (#151).
    """
    clean = validate_llm_base_url(url)
    host = (urlsplit(clean).hostname or "").lower()
    ips = lookup_host(host)
    if not ips or not all(is_local_ip(ip) for ip in ips):
        msg = (
            f"Local AI host '{host}' must resolve only to loopback or private (LAN) addresses; "
            "public, link-local and metadata hosts are refused."
        )
        raise ValueError(msg)
    if not free_local and not all(is_loopback_ip(ip) for ip in ips):
        msg = (
            f"Local AI host '{host}' is on a private (LAN) address: tick "
            "'Free on a private (LAN) address' to run it at US$ 0."
        )
        raise ValueError(msg)
    return clean


class _PinnedBackend(httpcore2.SyncBackend):
    """Open sockets only to the `base_url` host, at addresses `checked()` accepts (#151).

    URL, `Host` header and TLS SNI keep the name; only the socket target is pinned, so a
    later DNS answer, a redirect or another host cannot move the request.
    """

    def __init__(self, host: str, checked: Callable[[], tuple[str, ...]]) -> None:
        self._host = host
        self._checked = checked

    def connect_tcp(  # noqa: PLR0913
        self,
        host: str,
        port: int,
        timeout: float | None = None,
        local_address: str | None = None,
        socket_options: Iterable[Any] | None = None,
    ) -> httpcore2.NetworkStream:
        if host != self._host:
            msg = f"Refused LLM connection to another host: {host}"
            raise ValueError(msg)
        *first, last = self._checked()
        for ip in first:  # e.g. `localhost` gives `::1` first; Ollama listens on 127.0.0.1
            with contextlib.suppress(httpcore2.ConnectError, httpcore2.ConnectTimeout):
                return super().connect_tcp(ip, port, timeout, local_address, socket_options)
        return super().connect_tcp(last, port, timeout, local_address, socket_options)


def _pinned_http_client(
    host: str, checked: Callable[[], tuple[str, ...]], timeout: float
) -> httpx2.Client:
    transport = httpx2.HTTPTransport()  # an explicit transport already skips env proxies
    pool = transport._pool
    # httpx2 takes no network_backend argument; httpcore2's pool reads this attribute for
    # every new connection. Fail loudly instead of silently unpinned after an upgrade.
    if not isinstance(pool, httpcore2.ConnectionPool) or not hasattr(pool, "_network_backend"):
        msg = "httpcore2 changed: cannot pin the LLM transport (issue #151)"
        raise RuntimeError(msg)
    pool._network_backend = _PinnedBackend(host, checked)
    return httpx2.Client(
        transport=transport, follow_redirects=False, trust_env=False, timeout=timeout
    )


def _resolve_secret(secret: SecretStr | str | None, env_var: str, fallback: str) -> str:
    if isinstance(secret, SecretStr):
        return secret.get_secret_value().strip()
    if isinstance(secret, str):
        return secret.strip()
    return os.environ.get(env_var, fallback).strip() if env_var else ""


class UniversalOpenAILLM:
    """Generic OpenAI-compatible LLMPort adapter (OpenAI, Groq, Together, LM Studio, vLLM)."""

    SUPPORTED_LOCALES: tuple[str, ...] = ("pt-BR", "en-US")
    _REQUIRE_API_KEY: ClassVar[bool] = True
    _API_KEY_ENV: ClassVar[str] = "OPENAI_API_KEY"
    required_secrets: tuple[str, ...] = ("api_key",)
    header_secrets: tuple[str, ...] = ("api_key",)

    class Settings(BaseModel):
        model_config = ConfigDict(extra="forbid")
        base_url: str = Field(
            default_factory=lambda: os.environ.get("OPENAI_BASE_URL", "https://api.openai.com/v1")
        )
        api_key: SecretStr | None = Field(
            default_factory=lambda: SecretStr(os.environ.get("OPENAI_API_KEY", "test-openai-key"))
        )
        default_model: str = Field(
            default_factory=lambda: os.environ.get("OPENAI_MODEL", "gpt-4o-mini")
        )
        models_by_stage: dict[str, str] = Field(default_factory=dict)
        timeout_seconds: float = Field(default=60.0, gt=0.0, le=300.0)
        unit_cost_usd: Decimal = Field(
            default=Decimal("0"),
            ge=Decimal("0"),
            decimal_places=6,
            description="US$ per HTTP request; above 0 unless loopback, or LAN/ULA with free_local",
        )
        free_local: bool = Field(
            default=False,
            title=(
                "Free on a private (LAN) address — warning: a LAN proxy to a paid API "
                "is then not counted"
            ),
            description="Allow US$ 0 on an RFC 1918 or ULA host; loopback is always free",
        )

    settings: Settings
    client: OpenAI
    instructor_client: Any

    def __init__(
        self,
        settings: Settings | None = None,
        client: OpenAI | None = None,
        instructor_client: Any | None = None,
    ) -> None:
        self.settings = settings or self.Settings()
        api_key = (
            _resolve_secret(self.settings.api_key, self._API_KEY_ENV, "test-openai-key") or "ollama"
        )
        base_client = client or OpenAI(
            base_url=self.settings.base_url,
            api_key=sendable_key(self.settings, api_key, self._API_KEY_ENV),
            timeout=self.settings.timeout_seconds,
            max_retries=0,  # each HTTP request is a charged call (ADR-016)
            http_client=_pinned_http_client(
                self._host(), self._checked_addresses, self.settings.timeout_seconds
            ),
        )
        self.client = base_client
        if instructor_client is not None:
            self.instructor_client = instructor_client
        elif isinstance(base_client, OpenAI):
            self.instructor_client = instructor.from_openai(
                base_client,
                mode=instructor.Mode.JSON,
            )
        else:
            self.instructor_client = getattr(base_client, "instructor_client", None)

    def healthcheck(self) -> None:
        """Verify LLM endpoint URL and credentials (when required)."""
        validate_llm_base_url(self.settings.base_url)
        if self._REQUIRE_API_KEY and not _resolve_secret(
            self.settings.api_key, self._API_KEY_ENV, ""
        ):
            msg = "OpenAI-compatible API key is not configured"
            raise ValueError(msg)
        self.call_cost_usd()

    def _host(self) -> str:
        base_url = self.settings.base_url.strip()
        if origin_only(base_url) != "hidden address":
            with contextlib.suppress(httpx2.InvalidURL):
                return httpx2.URL(base_url).raw_host.decode("ascii")
        raise IntegrationMisconfigured(_ADDRESS_REFUSED)

    def _checked_addresses(self) -> tuple[str, ...]:
        """Addresses a call may connect to under the cost rule (ADR-016, issue #151)."""
        host = self._host()
        ips = lookup_host(host)
        if self.settings.unit_cost_usd > 0:
            if ips and not any(is_forbidden_llm_ip(ip) for ip in ips):
                return ips
            msg = (
                f"LLM host '{host}' did not resolve, or resolves to a link-local, metadata, "
                "unspecified or multicast address."
            )
            raise ValueError(msg)
        free = is_local_ip if self.settings.free_local else is_loopback_ip
        if ips and all(free(ip) for ip in ips):
            return ips
        msg = (
            f"Unknown cost: LLM host '{host}' is not loopback (or RFC 1918 / IPv6 ULA with "
            "free_local). Set unit_cost_usd (US$ per call) above 0 so the spend caps can "
            "count it, or let an admin set free_local for a trusted LAN server."
        )
        raise ValueError(msg)

    def call_cost_usd(self) -> Decimal:
        """US$ to record per call; refuse an endpoint with no price and no free host.

        A priced host is checked when the transport connects, so no lookup runs here.
        """
        if self.settings.unit_cost_usd == 0:
            self._checked_addresses()
        return self.settings.unit_cost_usd

    def complete(
        self,
        prompt: str,
        schema: type[Any] | None = None,
        *,
        model: str | None = None,
        system: str | None = None,
    ) -> dict[str, Any]:
        """Execute chat completion and return structured dictionary."""
        target_model = model or self.settings.default_model
        messages: list[ChatCompletionMessageParam] = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})

        if schema is not None:
            resp = self.instructor_client.chat.completions.create(
                model=target_model,
                response_model=schema,
                messages=messages,
                max_retries=0,  # one request per call; structured_call owns retries (ADR-016)
            )
            if isinstance(resp, BaseModel):
                return resp.model_dump()
            return dict(resp)

        raw_resp = self.client.chat.completions.create(
            model=target_model,
            messages=messages,
        )
        choice = raw_resp.choices[0] if raw_resp.choices else None
        content = choice.message.content if choice and choice.message else ""
        return {
            "result": content,
            "model": raw_resp.model,
            "id": raw_resp.id,
        }


class OllamaLLM(UniversalOpenAILLM):
    """Zero-key local Ollama LLMPort adapter talking to OpenAI-compatible /v1 API."""

    _REQUIRE_API_KEY: ClassVar[bool] = False
    _API_KEY_ENV: ClassVar[str] = ""
    required_secrets: tuple[str, ...] = ()

    class Settings(UniversalOpenAILLM.Settings):
        base_url: str = Field(
            default_factory=lambda: os.environ.get(
                "OLLAMA_BASE_URL",
                "http://localhost:11434/v1",
            )
        )
        api_key: SecretStr | None = Field(default_factory=lambda: SecretStr("ollama"))
        default_model: str = Field(
            default_factory=lambda: os.environ.get("OLLAMA_MODEL", "llama3.1:8b")
        )
