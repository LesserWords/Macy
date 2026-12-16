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

from engine.safe_http import is_local_ip, is_loopback_ip, lookup_host

_METADATA_HOSTNAMES = frozenset({"metadata.google.internal", "metadata"})
_METADATA_IPS = frozenset({ipaddress.ip_address("fd00:ec2::254")})


def _is_forbidden_ip(ip: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
        ip = ip.ipv4_mapped
    return ip.is_link_local or ip.is_multicast or ip.is_unspecified or ip in _METADATA_IPS


def validate_llm_base_url(url: str) -> str:
    """Validate HTTP(S) LLM endpoint URL, allowing local/LAN hosts while blocking cloud metadata."""
    clean = url.strip()
    parsed = urlsplit(clean)
    if parsed.scheme.lower() not in {"http", "https"} or not parsed.hostname:
        msg = f"Unsafe or invalid http/https URL: {url}"
        raise ValueError(msg)

    host = parsed.hostname.strip().lower()
    if host in _METADATA_HOSTNAMES:
        msg = f"Unsafe metadata host is forbidden: {host}"
        raise ValueError(msg)

    try:
        ip_obj = ipaddress.ip_address(host)
    except ValueError:
        ip_obj = None

    if ip_obj is not None and _is_forbidden_ip(ip_obj):
        msg = f"Unsafe link-local/unspecified IP is forbidden: {host}"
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
    transport = httpx2.HTTPTransport(trust_env=False)
    # ponytail: httpx2 takes no network_backend argument; httpcore2's pool reads this
    # attribute for every new connection. The pinning tests fail if that ever changes.
    transport._pool._network_backend = _PinnedBackend(host, checked)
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
            description="US$ per HTTP request; above 0 unless the host is loopback, LAN or ULA",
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
    calls_made: int

    def __init__(
        self,
        settings: Settings | None = None,
        client: OpenAI | None = None,
        instructor_client: Any | None = None,
    ) -> None:
        self.settings = settings or self.Settings()
        self.calls_made = 0  # HTTP requests sent; the ledger charges unit_cost_usd for each
        api_key = (
            _resolve_secret(self.settings.api_key, self._API_KEY_ENV, "test-openai-key") or "ollama"
        )
        base_client = client or OpenAI(
            base_url=self.settings.base_url,
            api_key=api_key,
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
        return httpx2.URL(self.settings.base_url.strip()).raw_host.decode("ascii")

    def _checked_addresses(self) -> tuple[str, ...]:
        """Addresses a call may connect to under the cost rule (ADR-016, issue #151)."""
        host = self._host()
        ips = lookup_host(host)
        if self.settings.unit_cost_usd > 0:
            if ips and not any(_is_forbidden_ip(ipaddress.ip_address(ip)) for ip in ips):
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

        self.calls_made += 1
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
