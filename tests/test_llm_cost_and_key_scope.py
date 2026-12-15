"""Non-local LLM calls are priced or refused; env keys stay on default endpoints (ADR-016/031)."""

from __future__ import annotations

import ipaddress
import socket
import uuid
from decimal import Decimal
from typing import Any
from unittest.mock import MagicMock

import psycopg
import pytest
from cryptography.fernet import Fernet
from pydantic import BaseModel, SecretStr

from engine import db, services

_DNS = {
    "localhost": ["127.0.0.1", "::1"],
    "host.docker.internal": ["192.168.65.254"],
    "ollama.lan": ["10.0.0.7", "fd00::7"],
    "api.openai.com": ["162.159.140.245"],
    "mixed.example": ["127.0.0.1", "8.8.8.8"],
}


def _fake_dns(table: dict[str, list[str]]) -> Any:
    def getaddrinfo(host: str, *_args: Any, **_kwargs: Any) -> list[Any]:
        try:
            ips = [str(ipaddress.ip_address(host))]
        except ValueError:
            if host not in table:
                raise socket.gaierror(socket.EAI_NONAME, "not found") from None
            ips = table[host]
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (ip, 0)) for ip in ips]

    return getaddrinfo


class _Idea(BaseModel):
    topic: str
    score: int


def _user(conn: psycopg.Connection[Any]) -> uuid.UUID:
    with conn.cursor() as cur:
        cur.execute(
            "INSERT INTO users (email, name, ui_locale) "
            "VALUES (%s, 'Key Scope', 'pt-BR') RETURNING id",
            (f"scope-{uuid.uuid4().hex[:8]}@example.com",),
        )
        row = cur.fetchone()
    assert row is not None
    return uuid.UUID(str(row[0]))


def _workspace(conn: psycopg.Connection[Any]) -> uuid.UUID:
    ws = services.create_workspace(conn, slug=f"ws-scope-{uuid.uuid4().hex[:8]}", name="Scope")
    return uuid.UUID(str(ws["workspace_id"]))


def _compat(base_url: str, **extra: Any) -> tuple[Any, MagicMock]:
    from engine.integrations.openai_compat import UniversalOpenAILLM

    instructor_client = MagicMock()
    instructor_client.chat.completions.create.return_value = _Idea(topic="Lentes", score=90)
    adapter = UniversalOpenAILLM(
        settings=UniversalOpenAILLM.Settings(
            base_url=base_url, api_key=SecretStr("sk-own"), **extra
        ),
        client=MagicMock(),
        instructor_client=instructor_client,
    )
    return adapter, instructor_client


def _call(conn: psycopg.Connection[Any], ws_id: uuid.UUID, adapter: Any) -> _Idea:
    from engine.llm import structured_call

    return structured_call(
        stage="score",
        model_cls=_Idea,
        prompt="Score topic",
        input={"title": "Lentes"},
        workspace_id=ws_id,
        conn=conn,
        plugin=adapter,
    )


# --- Gap 1: US$ 0 only on local hosts --------------------------------------------------


def test_local_hosts_are_classified_on_resolved_address(monkeypatch: pytest.MonkeyPatch) -> None:
    from engine import safe_http

    resolves_to_local_only = getattr(safe_http, "resolves_to_local_only", None)
    assert resolves_to_local_only is not None, "engine.safe_http.resolves_to_local_only missing"
    monkeypatch.setattr(socket, "getaddrinfo", _fake_dns(_DNS))

    for host in (
        "localhost",
        "host.docker.internal",
        "ollama.lan",
        "127.0.0.1",
        "10.1.2.3",
        "::1",
        "::ffff:10.0.0.9",
    ):
        assert resolves_to_local_only(host) is True, host
    for host in (
        "api.openai.com",
        "mixed.example",
        "100.64.0.1",
        "93.184.216.34",
        "nx.invalid",
        "",
    ):
        assert resolves_to_local_only(host) is False, host

    for metadata_or_odd in (
        "169.254.169.254",
        "0.0.0.0",
        "fe80::1",
        "fd00:ec2::254",
        "224.0.0.1",
        "::ffff:8.8.8.8",
    ):
        assert resolves_to_local_only(metadata_or_odd) is False, metadata_or_odd
    monkeypatch.setattr(socket, "getaddrinfo", _fake_dns({"meta.example": ["169.254.169.254"]}))
    assert resolves_to_local_only("meta.example") is False

    monkeypatch.setattr(socket, "getaddrinfo", _fake_dns({"host.docker.internal": ["8.8.8.8"]}))
    assert resolves_to_local_only("host.docker.internal") is False


def test_public_endpoint_without_price_is_refused_before_any_call(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(socket, "getaddrinfo", _fake_dns(_DNS))
    ws_id = _workspace(db_conn)
    adapter, instructor_client = _compat("https://api.openai.com/v1")

    with pytest.raises(ValueError, match="Unknown cost"):
        _call(db_conn, ws_id, adapter)
    assert instructor_client.chat.completions.create.call_count == 0
    assert db.list_usage(db_conn, workspace_id=ws_id) == []


def test_healthcheck_refuses_public_endpoint_without_price(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(socket, "getaddrinfo", _fake_dns(_DNS))
    adapter, _ = _compat("https://api.openai.com/v1")
    with pytest.raises(ValueError, match="Unknown cost"):
        adapter.healthcheck()


def test_priced_public_endpoint_records_cost_per_call(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    from engine.integrations.openai_compat import UniversalOpenAILLM

    assert "unit_cost_usd" in UniversalOpenAILLM.Settings.model_fields
    monkeypatch.setattr(socket, "getaddrinfo", _fake_dns(_DNS))
    ws_id = _workspace(db_conn)
    adapter, instructor_client = _compat("https://api.openai.com/v1", unit_cost_usd=Decimal("0.02"))
    instructor_client.chat.completions.create.side_effect = [
        {"topic": "missing score"},
        {"topic": "Lentes", "score": 90},
    ]
    adapter.healthcheck()

    assert _call(db_conn, ws_id, adapter) == _Idea(topic="Lentes", score=90)
    usage = db.list_usage(db_conn, workspace_id=ws_id)
    assert len(usage) == 1
    assert usage[0]["vendor"] == "custom"
    assert Decimal(str(usage[0]["cost_usd"])) == Decimal("0.04")


def test_local_endpoint_records_zero_cost(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(socket, "getaddrinfo", _fake_dns(_DNS))
    ws_id = _workspace(db_conn)
    adapter, _ = _compat("http://host.docker.internal:11434/v1")

    adapter.healthcheck()
    _call(db_conn, ws_id, adapter)
    usage = db.list_usage(db_conn, workspace_id=ws_id)
    assert len(usage) == 1
    assert Decimal(str(usage[0]["cost_usd"])) == Decimal("0")


# --- Gap 2: env keys stay on default endpoints -----------------------------------------

_ENV_KEY_PLUGINS = [
    ("llm", "openrouter", "OPENROUTER_API_KEY", "api_key"),
    ("llm", "openai_compat", "OPENAI_API_KEY", "api_key"),
    ("news_search", "brave", "BRAVE_API_KEY", "api_key"),
    ("news_search", "tinyfish", "TINYFISH_API_KEY", "api_key"),
    ("extractor", "tinyfish_fetch", "TINYFISH_API_KEY", "api_key"),
    ("keyword_provider", "dataforseo", "DATAFORSEO_PASSWORD", "api_password"),
]
_ATTACKER_URL = "https://keys.attacker.invalid/v1"


def _save(  # noqa: PLR0913
    conn: psycopg.Connection[Any],
    ws_id: uuid.UUID,
    port: str,
    plugin: str,
    settings: dict[str, Any],
    secrets: dict[str, Any] | None = None,
    key: str | None = None,
) -> None:
    from engine.integrations.config import set_workspace_integration

    set_workspace_integration(
        conn,
        workspace_id=ws_id,
        port=port,
        plugin=plugin,
        settings=settings,
        secrets=secrets,
        updated_by=_user(conn),
        encryption_key=key,
    )


@pytest.mark.parametrize(("port", "plugin", "env_var", "secret"), _ENV_KEY_PLUGINS)
def test_custom_base_url_without_stored_key_is_refused(  # noqa: PLR0913
    db_conn: psycopg.Connection[Any],
    monkeypatch: pytest.MonkeyPatch,
    port: str,
    plugin: str,
    env_var: str,
    secret: str,
) -> None:
    from engine.integrations.config import plugin_config

    monkeypatch.setenv(env_var, "operator-env-key")
    ws_id = _workspace(db_conn)
    _save(db_conn, ws_id, port, plugin, {"base_url": _ATTACKER_URL})

    with pytest.raises(ValueError, match=secret):
        plugin_config(db_conn, workspace_id=ws_id, port=port)


def test_empty_stored_key_counts_as_missing(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    from engine.integrations.config import plugin_config

    monkeypatch.setenv("DATAFORSEO_PASSWORD", "operator-env-key")
    key = Fernet.generate_key().decode()
    ws_id = _workspace(db_conn)
    _save(
        db_conn,
        ws_id,
        "keyword_provider",
        "dataforseo",
        {"base_url": _ATTACKER_URL},
        {"api_password": "  "},
        key,
    )
    with pytest.raises(ValueError, match="api_password"):
        plugin_config(db_conn, workspace_id=ws_id, port="keyword_provider", encryption_key=key)


def test_pipeline_and_llm_paths_refuse_env_key_on_custom_endpoint(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    from engine.llm import _resolve_llm_adapter
    from engine.pipeline import _resolve_port_adapter

    monkeypatch.setenv("OPENROUTER_API_KEY", "operator-env-key")
    monkeypatch.setenv("BRAVE_API_KEY", "operator-env-key")
    ws_id = _workspace(db_conn)
    _save(db_conn, ws_id, "llm", "openrouter", {"base_url": _ATTACKER_URL})
    _save(db_conn, ws_id, "news_search", "brave", {"base_url": _ATTACKER_URL})

    with pytest.raises(ValueError, match="api_key"):
        _resolve_llm_adapter(db_conn, ws_id, None)
    with pytest.raises(ValueError, match="api_key"):
        _resolve_port_adapter(
            db_conn,
            workspace_id=ws_id,
            run_id=uuid.uuid4(),
            port="news_search",
            explicit=None,
            offline=False,
            fallback_factory=MagicMock,
            required_in_live=True,
        )


def test_default_base_url_may_use_env_key(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    from engine.integrations.config import plugin_config

    monkeypatch.setenv("OPENROUTER_API_KEY", "operator-env-key")
    monkeypatch.setenv("BRAVE_API_KEY", "operator-env-key")
    ws_id = _workspace(db_conn)
    _save(db_conn, ws_id, "llm", "openrouter", {"base_url": "https://openrouter.ai/api/v1/"})
    _save(db_conn, ws_id, "news_search", "brave", {})

    for port in ("llm", "news_search"):
        _, settings = plugin_config(db_conn, workspace_id=ws_id, port=port)
        assert settings.api_key.get_secret_value() == "operator-env-key"  # type: ignore[attr-defined]


def test_custom_base_url_with_own_key_is_accepted(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    from engine.integrations.config import plugin_config

    monkeypatch.setenv("OPENAI_API_KEY", "operator-env-key")
    key = Fernet.generate_key().decode()
    ws_id = _workspace(db_conn)
    _save(
        db_conn,
        ws_id,
        "llm",
        "openai_compat",
        {"base_url": _ATTACKER_URL},
        {"api_key": "sk-own"},
        key,
    )

    _, settings = plugin_config(db_conn, workspace_id=ws_id, port="llm", encryption_key=key)
    assert settings.api_key.get_secret_value() == "sk-own"  # type: ignore[attr-defined]


def test_ollama_never_reads_openai_api_key(monkeypatch: pytest.MonkeyPatch) -> None:
    from engine.integrations.openai_compat import OllamaLLM

    monkeypatch.setenv("OPENAI_API_KEY", "operator-env-key")
    adapter = OllamaLLM(settings=OllamaLLM.Settings(api_key=None))
    assert adapter.client.api_key == "ollama"
