"""Non-local LLM calls are priced or refused; env keys stay on default endpoints (ADR-016/031)."""

from __future__ import annotations

import ipaddress
import socket
import uuid
from datetime import UTC, datetime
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

    safe_http._lookup_cache.clear()  # a new DNS answer, not the cached one (#151)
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
    adapter, _ = _compat("http://host.docker.internal:11434/v1", free_local=True)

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


@pytest.mark.parametrize(
    "base_url",
    [
        "https://OPENROUTER.AI/api/v1",
        "https://openrouter.ai:443/api/v1",
        "https://openrouter.ai@evil.invalid/api/v1",
        "https://openrouter.ai\uff20evil.invalid/api/v1",
        "https://openrouter.ai/api/v1?q=1",
        "https://openrouter.ai/api/v1#frag",
        "https://[2001:db8::1]/api/v1",
    ],
)
def test_default_url_variants_do_not_get_the_env_key(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch, base_url: str
) -> None:
    from engine.integrations.config import plugin_config
    from engine.integrations.registry import IntegrationMisconfigured

    monkeypatch.setenv("OPENROUTER_API_KEY", "operator-env-key")
    ws_id = _workspace(db_conn)
    _save(db_conn, ws_id, "llm", "openrouter", {"base_url": base_url})

    with pytest.raises(IntegrationMisconfigured, match="api_key"):
        plugin_config(db_conn, workspace_id=ws_id, port="llm")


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


def test_structured_call_refuses_env_key_on_custom_endpoint(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    from engine.llm import structured_call

    monkeypatch.setenv("OPENROUTER_API_KEY", "operator-env-key")
    ws_id = _workspace(db_conn)
    _save(db_conn, ws_id, "llm", "openrouter", {"base_url": _ATTACKER_URL})

    with pytest.raises(ValueError, match="api_key"):
        structured_call(
            stage="score",
            model_cls=_Idea,
            prompt="Score topic",
            input="Lentes",
            workspace_id=ws_id,
            conn=db_conn,
        )


def test_run_with_refused_endpoint_fails_instead_of_staying_running(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    from engine import pipeline
    from tests.test_pipeline import _make_pipeline_run, _setup_test_workspace_and_campaign

    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("BRAVE_API_KEY", "operator-env-key")
    ws_id, user_id, camp_id = _setup_test_workspace_and_campaign(db_conn)
    _save(db_conn, ws_id, "news_search", "brave", {"base_url": _ATTACKER_URL})
    run_id = _make_pipeline_run(db_conn, workspace_id=ws_id, campaign_id=camp_id, user_id=user_id)

    run = pipeline.execute_run(db_conn, run_id, workspace_id=ws_id)
    assert run["status"] == "failed"
    assert "api_key" in str(run["error"])


def test_connection_test_records_refused_endpoint(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    from tests.test_mcp_spend import _seed_spend_workspace

    monkeypatch.setenv("BRAVE_API_KEY", "operator-env-key")
    ws = _seed_spend_workspace(db_conn, tag="keyscope")
    ws_id = ws["workspace_id"]
    _save(db_conn, ws_id, "news_search", "brave", {"base_url": _ATTACKER_URL})
    db.update_workspace_integration_test_status(
        db_conn,
        workspace_id=ws_id,
        port="news_search",
        last_test_ok=True,
        last_tested_at=datetime.now(UTC),
    )

    with pytest.raises(ValueError, match="api_key"):
        services.test_integration(
            db_conn, workspace_id=ws_id, user_id=ws["owner_id"], port="news_search"
        )
    row = db.get_workspace_integration(db_conn, workspace_id=ws_id, port="news_search")
    assert row is not None
    assert row["last_test_ok"] is False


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


def _transport_llm(
    monkeypatch: pytest.MonkeyPatch, replies: list[tuple[int, str]], unit_cost: str
) -> tuple[Any, list[int]]:
    """Adapter-built openai client + real instructor over a mock transport; counts requests."""
    import httpx2 as httpx
    from openai import OpenAI

    from engine.integrations import openai_compat

    requests = [0]

    def handler(_request: httpx.Request) -> httpx.Response:
        status, content = replies[min(requests[0], len(replies) - 1)]
        requests[0] += 1
        if status != 200:  # noqa: PLR2004
            return httpx.Response(status, json={"error": {"message": "upstream"}})
        return httpx.Response(
            200,
            json={
                "id": "cmp",
                "object": "chat.completion",
                "created": 0,
                "model": "gpt-4o-mini",
                "choices": [
                    {
                        "index": 0,
                        "finish_reason": "stop",
                        "message": {"role": "assistant", "content": content},
                    }
                ],
                "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2},
            },
        )

    class _MockTransportOpenAI(OpenAI):
        def __init__(self, **kwargs: Any) -> None:
            kwargs["http_client"] = httpx.Client(transport=httpx.MockTransport(handler))
            super().__init__(**kwargs)

    monkeypatch.setattr(openai_compat, "OpenAI", _MockTransportOpenAI)
    adapter = openai_compat.UniversalOpenAILLM(
        settings=openai_compat.UniversalOpenAILLM.Settings(
            base_url="https://api.openai.com/v1",
            api_key=SecretStr("sk-own"),
            unit_cost_usd=Decimal(unit_cost),
        ),
    )
    return adapter, requests


def test_every_http_request_is_recorded_including_failures(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    from instructor.core.exceptions import InstructorRetryException

    bad, good = '{"topic": "x"}', '{"topic": "Lentes", "score": 90}'
    ws_id = _workspace(db_conn)

    adapter, requests = _transport_llm(monkeypatch, [(200, bad), (200, good)], "0.02")
    assert _call(db_conn, ws_id, adapter) == _Idea(topic="Lentes", score=90)
    assert requests[0] == 2
    costs = [Decimal(str(r["cost_usd"])) for r in db.list_usage(db_conn, workspace_id=ws_id)]
    assert costs == [Decimal("0.04")]

    failing, failing_requests = _transport_llm(monkeypatch, [(200, bad)], "0.02")
    with pytest.raises(InstructorRetryException):
        _call(db_conn, ws_id, failing)
    assert failing_requests[0] == 3
    costs = sorted(Decimal(str(r["cost_usd"])) for r in db.list_usage(db_conn, workspace_id=ws_id))
    assert costs == [Decimal("0.04"), Decimal("0.06")]


@pytest.mark.parametrize("status", [500, 401])
def test_provider_error_is_sent_once_and_charged(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch, status: int
) -> None:
    """No hidden SDK retry on 5xx and no re-ask on a non-validation error (ADR-016)."""
    from instructor.core.exceptions import InstructorRetryException

    ws_id = _workspace(db_conn)
    adapter, requests = _transport_llm(
        monkeypatch, [(status, ""), (200, '{"topic": "Lentes", "score": 90}')], "0.02"
    )
    with pytest.raises(InstructorRetryException):
        _call(db_conn, ws_id, adapter)
    assert requests[0] == 1
    costs = [Decimal(str(r["cost_usd"])) for r in db.list_usage(db_conn, workspace_id=ws_id)]
    assert costs == [Decimal("0.02")]


def test_verify_claims_llm_escalation_is_priced_or_refused(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    from tests.test_mcp_spend import _seed_spend_workspace

    monkeypatch.setattr(socket, "getaddrinfo", _fake_dns(_DNS))
    ws = _seed_spend_workspace(db_conn, tag="claims")
    args = {
        "workspace_id": ws["workspace_id"],
        "user_id": ws["owner_id"],
        "claims": ["Optical sales grew 18% in 2026."],
        "passages": ["In 2026, optical sales grew 18% nationwide."],
    }

    unpriced, unpriced_instructor = _compat("https://api.openai.com/v1")
    with pytest.raises(ValueError, match="Unknown cost"):
        services.verify_claims(db_conn, llm_adapter=unpriced, **args)
    assert unpriced_instructor.chat.completions.create.call_count == 0

    priced, priced_instructor = _compat("https://api.openai.com/v1", unit_cost_usd=Decimal("0.02"))
    priced_instructor.chat.completions.create.return_value = {
        "verdict": "supported",
        "confidence": 0.9,
        "evidence_quote": "optical sales grew 18%",
    }
    services.verify_claims(db_conn, llm_adapter=priced, **args)
    rows = db.list_usage(db_conn, workspace_id=ws["workspace_id"])
    llm_rows = [r for r in rows if r["stage"] == "verify_claims" and r["vendor"] == "custom"]
    assert [Decimal(str(r["cost_usd"])) for r in llm_rows] == [Decimal("0.02")]


def test_unit_cost_keeps_ledger_precision() -> None:
    from pydantic import ValidationError

    from engine.integrations.openai_compat import UniversalOpenAILLM

    with pytest.raises(ValidationError):
        UniversalOpenAILLM.Settings(unit_cost_usd=Decimal("0.0000001"))


# --- OpenRouter cost and ADR-046 child settings (#147 review) ----------------------------


def test_openrouter_requests_usage_accounting() -> None:
    from engine.llm import build_openrouter_call_params

    params = build_openrouter_call_params(prompt="p", input_data="x")
    assert params["extra_body"].get("usage") == {"include": True}


def test_openrouter_missing_cost_keeps_the_row_and_fails(
    db_conn: psycopg.Connection[Any],
) -> None:
    from engine.integrations.openrouter import OpenRouterLLM
    from engine.llm import structured_call

    completion = MagicMock()
    completion.id = "gen-no-cost"
    completion.usage = MagicMock(cost=None, model_extra={}, prompt_tokens=5, completion_tokens=5)
    completion.usage.prompt_tokens_details = None
    instructor_client = MagicMock()
    instructor_client.chat.completions.create_with_completion.return_value = (
        _Idea(topic="Lentes", score=90),
        completion,
    )
    adapter = OpenRouterLLM(client=MagicMock(), instructor_client=instructor_client)
    ws_id = _workspace(db_conn)

    with pytest.raises(ValueError, match="usage.cost"):
        structured_call(
            stage="score",
            model_cls=_Idea,
            prompt="Score topic",
            input="Lentes",
            workspace_id=ws_id,
            conn=db_conn,
            plugin=adapter,
        )
    rows = db.list_usage(db_conn, workspace_id=ws_id)
    assert [(r["generation_id"], r["input_tokens"]) for r in rows] == [("gen-no-cost", 5)]
    # Caps must see it: a conservative estimate, never US$ 0 (10 tokens, US$ 0.01 floor).
    assert Decimal(str(rows[0]["cost_usd"])) == Decimal("0.01")


def test_child_settings_are_keyed_by_port_and_need_real_cost() -> None:
    from engine.integrations import config
    from engine.integrations.registry import get_plugin

    child_settings: dict[Any, Any] = dict(config.CHILD_SETTINGS)
    for key in child_settings:
        assert isinstance(key, tuple), key
        port, plugin = key
        plugin_cls = get_plugin(port, plugin)
        # `fake` is allowlisted for tests only: it spends nothing.
        assert getattr(plugin_cls, "reports_real_cost", False) or plugin == "fake", key
    assert ("news_search", "fake") not in child_settings


# --- Parent review of #150 -------------------------------------------------------------


def _openrouter_completion(cost: str | None, gen_id: str = "gen-1") -> MagicMock:
    completion = MagicMock()
    completion.id = gen_id
    completion.usage = MagicMock(
        cost=None if cost is None else float(cost),
        model_extra={},
        prompt_tokens=5,
        completion_tokens=5,
    )
    completion.usage.prompt_tokens_details = None
    return completion


def test_verify_claims_escalation_on_openrouter_records_provider_cost(
    db_conn: psycopg.Connection[Any],
) -> None:
    from engine.integrations.openrouter import OpenRouterLLM
    from tests.test_mcp_spend import _seed_spend_workspace

    ws = _seed_spend_workspace(db_conn, tag="orclaims")
    verdict = {
        "verdict": "supported",
        "confidence": 0.9,
        "evidence_quote": "optical sales grew 18%",
    }
    instructor_client = MagicMock()
    instructor_client.chat.completions.create.return_value = verdict
    instructor_client.chat.completions.create_with_completion.side_effect = lambda **kw: (
        kw["response_model"](**verdict),
        _openrouter_completion("0.003", "gen-claim"),
    )
    adapter = OpenRouterLLM(client=MagicMock(), instructor_client=instructor_client)

    services.verify_claims(
        db_conn,
        workspace_id=ws["workspace_id"],
        user_id=ws["owner_id"],
        claims=["Optical sales grew 18% in 2026."],
        passages=["In 2026, optical sales grew 18% nationwide."],
        llm_adapter=adapter,
    )
    rows = db.list_usage(db_conn, workspace_id=ws["workspace_id"])
    llm_rows = [(r["vendor"], Decimal(str(r["cost_usd"]))) for r in rows if r["generation_id"]]
    assert llm_rows == [("openrouter", Decimal("0.003000"))]
    sent = instructor_client.chat.completions.create_with_completion.call_args.kwargs["messages"]
    assert sent[-1]["role"] == "user"
    assert "Optical sales grew 18% in 2026." in str(sent[-1]["content"])


def _openrouter_transport(
    monkeypatch: pytest.MonkeyPatch, replies: list[tuple[int, str]]
) -> tuple[Any, list[int]]:
    """OpenRouterLLM with its own openai client over a mock transport; counts requests."""
    import httpx2 as httpx
    from openai import OpenAI

    from engine.integrations import openrouter

    requests = [0]

    def handler(_request: httpx.Request) -> httpx.Response:
        status, content = replies[min(requests[0], len(replies) - 1)]
        requests[0] += 1
        if status != 200:  # noqa: PLR2004
            return httpx.Response(status, json={"error": {"message": "upstream"}})
        return httpx.Response(
            200,
            json={
                "id": f"gen-{requests[0]}",
                "object": "chat.completion",
                "created": 0,
                "model": "openai/gpt-4o-mini",
                "choices": [
                    {
                        "index": 0,
                        "finish_reason": "stop",
                        "message": {"role": "assistant", "content": content},
                    }
                ],
                "usage": {
                    "prompt_tokens": 1,
                    "completion_tokens": 1,
                    "total_tokens": 2,
                    "cost": 0.001,
                },
            },
        )

    class _MockTransportOpenAI(OpenAI):
        def __init__(self, **kwargs: Any) -> None:
            kwargs["http_client"] = httpx.Client(transport=httpx.MockTransport(handler))
            super().__init__(**kwargs)

    monkeypatch.setattr(openrouter, "OpenAI", _MockTransportOpenAI)
    adapter = openrouter.OpenRouterLLM(
        settings=openrouter.OpenRouterLLM.Settings(api_key=SecretStr("sk-or-own"))
    )
    return adapter, requests


def test_openrouter_provider_error_is_sent_once(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    from instructor.core.exceptions import InstructorRetryException

    ws_id = _workspace(db_conn)
    adapter, requests = _openrouter_transport(
        monkeypatch, [(500, ""), (200, '{"topic": "Lentes", "score": 90}')]
    )
    with pytest.raises(InstructorRetryException):
        _call(db_conn, ws_id, adapter)
    assert requests[0] == 1

    # A bad answer, then a 500: the bad answer was paid for and is charged.
    flaky, flaky_requests = _openrouter_transport(monkeypatch, [(200, '{"topic": "x"}'), (500, "")])
    with pytest.raises(InstructorRetryException):
        _call(db_conn, ws_id, flaky)
    assert flaky_requests[0] == 2
    costs = [Decimal(str(r["cost_usd"])) for r in db.list_usage(db_conn, workspace_id=ws_id)]
    assert costs == [Decimal("0.001")]


def test_openrouter_404_still_uses_the_json_fallback(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    """OpenRouter answers 404 when no endpoint supports strict JSON schema (ADR-007)."""
    ws_id = _workspace(db_conn)
    adapter, requests = _openrouter_transport(
        monkeypatch, [(404, ""), (200, '{"topic": "Lentes", "score": 90}')]
    )
    assert _call(db_conn, ws_id, adapter).model_dump() == {"topic": "Lentes", "score": 90}
    assert requests[0] == 2


def test_openrouter_failed_parse_attempts_are_charged(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    from pydantic import ValidationError

    bad, good = '{"topic": "x"}', '{"topic": "Lentes", "score": 90}'
    ws_id = _workspace(db_conn)

    def spent() -> Decimal:
        rows = db.list_usage(db_conn, workspace_id=ws_id)
        return sum((Decimal(str(r["cost_usd"])) for r in rows), Decimal(0))

    adapter, requests = _openrouter_transport(monkeypatch, [(200, bad), (200, good)])
    assert _call(db_conn, ws_id, adapter).model_dump() == {"topic": "Lentes", "score": 90}
    assert (requests[0], spent()) == (2, Decimal("0.002"))

    failing, failing_requests = _openrouter_transport(monkeypatch, [(200, bad)])
    with pytest.raises(ValidationError):
        _call(db_conn, ws_id, failing)
    assert failing_requests[0] == 4  # three instructor attempts, then the JSON fallback (ADR-007)
    assert spent() == Decimal("0.002") + Decimal("0.004")


def _no_cost_openrouter() -> Any:
    from engine.integrations.openrouter import OpenRouterLLM

    instructor_client = MagicMock()
    instructor_client.chat.completions.create_with_completion.side_effect = lambda **kw: (
        kw["response_model"](headline="Lentes", summary="Vendas subiram"),
        _openrouter_completion(None),
    )
    return OpenRouterLLM(client=MagicMock(), instructor_client=instructor_client)


def test_research_item_with_missing_cost_fails_the_run(
    db_conn: psycopg.Connection[Any],
) -> None:
    from engine import research
    from engine.contracts import ResearchRecord
    from engine.integrations.fakes import FakeExtractor
    from tests.test_m12_02_hydration_and_brief_depth import _seed_brief_env
    from tests.test_pipeline import _make_pipeline_run, _setup_test_workspace_and_campaign

    ws_id, user_id, camp_id = _setup_test_workspace_and_campaign(db_conn)
    run_id = _make_pipeline_run(db_conn, workspace_id=ws_id, campaign_id=camp_id, user_id=user_id)
    url = "https://news.example.com/lentes"

    with pytest.raises(ValueError, match="usage.cost"):
        research.process_feed_item(
            db_conn,
            workspace_id=ws_id,
            run_id=run_id,
            source_row={"name": "News", "role": "news"},
            item=ResearchRecord(headline="Lentes", source="News", url=url, summary="s"),
            extractor_adapter=FakeExtractor(),
            llm_adapter=_no_cost_openrouter(),
        )

    env = _seed_brief_env(db_conn, research_depth="shallow", extraction_status="snippet_only")

    class _OkExtractor(FakeExtractor):
        def extract(self, url: str, html: str | None = None) -> ResearchRecord:
            record = super().extract(url, html)
            return record.model_copy(update={"raw": {"fetch_status": "ok"}})

    with pytest.raises(ValueError, match="usage.cost"):
        research.hydrate_primary_document(
            db_conn,
            workspace_id=env["workspace_id"],
            document_id=env["document_id"],
            run_id=env["run_id"],
            extractor_adapter=_OkExtractor(),
            llm_adapter=_no_cost_openrouter(),
        )


def test_priced_call_checks_the_run_cap_before_the_request(
    db_conn: psycopg.Connection[Any],
) -> None:
    from engine import budget
    from engine.llm import structured_call
    from tests.test_pipeline import _make_pipeline_run, _setup_test_workspace_and_campaign

    ws_id, user_id, camp_id = _setup_test_workspace_and_campaign(db_conn)
    run_id = _make_pipeline_run(db_conn, workspace_id=ws_id, campaign_id=camp_id, user_id=user_id)
    with db_conn.cursor() as cur:
        cur.execute("UPDATE runs SET run_cap_usd = 0.01 WHERE id = %s", (run_id,))
    adapter, instructor_client = _compat("https://api.openai.com/v1", unit_cost_usd=Decimal("0.02"))

    call: dict[str, Any] = {
        "stage": "score",
        "model_cls": _Idea,
        "prompt": "Score topic",
        "input": {"title": "Lentes"},
        "workspace_id": ws_id,
        "run_id": run_id,
        "conn": db_conn,
        "plugin": adapter,
    }
    with pytest.raises(budget.BudgetCapReached):
        structured_call(**call)
    assert instructor_client.chat.completions.create.call_count == 0

    # The run cap fits, but this month already spent all but US$ 0.01 of the campaign cap.
    campaign = db.get_campaign(db_conn, workspace_id=ws_id, campaign_id=camp_id)
    assert campaign is not None
    monthly_cap = Decimal(str(campaign["monthly_cap_usd"]))
    with db_conn.cursor() as cur:
        cur.execute("UPDATE runs SET run_cap_usd = %s WHERE id = %s", (monthly_cap, run_id))
    db.record_usage(
        db_conn,
        workspace_id=ws_id,
        run_id=None,
        stage="score",
        kind="llm",
        vendor="custom",
        model="m",
        units=Decimal(1),
        cost_usd=monthly_cap - Decimal("0.01"),
    )
    with pytest.raises(budget.MonthlyCapReached):
        structured_call(**call)
    assert instructor_client.chat.completions.create.call_count == 0


def test_brief_keywords_fail_on_refused_endpoint(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    import importlib

    from engine.integrations.registry import IntegrationMisconfigured
    from tests.test_pipeline import _make_pipeline_run, _setup_test_workspace_and_campaign

    monkeypatch.setenv("DATAFORSEO_PASSWORD", "operator-env-password")
    ws_id, user_id, camp_id = _setup_test_workspace_and_campaign(db_conn)
    run_id = _make_pipeline_run(db_conn, workspace_id=ws_id, campaign_id=camp_id, user_id=user_id)
    _save(
        db_conn,
        ws_id,
        "keyword_provider",
        "dataforseo",
        {"base_url": _ATTACKER_URL, "api_login": "me@example.com"},
    )

    with pytest.raises(IntegrationMisconfigured):
        importlib.import_module("engine.strategy.brief")._resolve_brief_keywords(
            db_conn,
            {
                "workspace_id": ws_id,
                "run_id": run_id,
                "record_payload": {"headline": "Lentes de contato"},
            },
            offline=False,
            keyword_provider=None,
        )


def test_retry_checks_the_cap_with_earlier_attempts(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    from engine import budget
    from engine.llm import structured_call
    from tests.test_pipeline import _make_pipeline_run, _setup_test_workspace_and_campaign

    ws_id, user_id, camp_id = _setup_test_workspace_and_campaign(db_conn)
    run_id = _make_pipeline_run(db_conn, workspace_id=ws_id, campaign_id=camp_id, user_id=user_id)
    with db_conn.cursor() as cur:
        cur.execute("UPDATE runs SET run_cap_usd = 0.03 WHERE id = %s", (run_id,))
    adapter, requests = _transport_llm(
        monkeypatch, [(200, '{"topic": "x"}'), (200, '{"topic": "Lentes", "score": 90}')], "0.02"
    )

    with pytest.raises(budget.BudgetCapReached):
        structured_call(
            stage="score",
            model_cls=_Idea,
            prompt="Score topic",
            input={"title": "Lentes"},
            workspace_id=ws_id,
            run_id=run_id,
            conn=db_conn,
            plugin=adapter,
        )
    assert requests[0] == 1


def test_run_stopping_errors_are_not_swallowed(
    db_conn: psycopg.Connection[Any],
) -> None:
    import importlib

    from engine import budget, research
    from engine.contracts import ResearchRecord
    from engine.integrations.fakes import FakeExtractor
    from tests.test_pipeline import _make_pipeline_run, _setup_test_workspace_and_campaign

    ws_id, user_id, camp_id = _setup_test_workspace_and_campaign(db_conn)
    run_id = _make_pipeline_run(db_conn, workspace_id=ws_id, campaign_id=camp_id, user_id=user_id)
    doc = db.upsert_document(
        db_conn,
        workspace_id=ws_id,
        url="https://news.example.com/rerun",
        canonical_url="https://news.example.com/rerun",
        title="Lentes",
        date_status="unverified",
        fetch_status="ok",
    )
    failed = db.upsert_research_record(
        db_conn,
        workspace_id=ws_id,
        run_id=run_id,
        document_id=uuid.UUID(str(doc["id"])),
        status="failed",
        schema_version=1,
        payload={"url": "https://news.example.com/rerun"},
    )

    # Re-running a failed item must not swallow a missing provider cost.
    with pytest.raises(ValueError, match="usage.cost"):
        research.re_run_failed_record(
            db_conn,
            workspace_id=ws_id,
            record_id=uuid.UUID(str(failed["id"])),
            llm_adapter=_no_cost_openrouter(),
        )

    # Brief evidence-fact extraction must not swallow it either.
    brief_mod = importlib.import_module("engine.strategy.brief")
    with pytest.raises(ValueError, match="usage.cost"):
        brief_mod._maybe_extract_attached_facts(
            db_conn,
            workspace_id=ws_id,
            doc_row=doc,
            canonical=str(doc["canonical_url"]),
            attach_cfg=brief_mod._EvidenceAttachmentConfig(
                run_id=run_id, llm_adapter=_no_cost_openrouter(), extract_facts=True
            ),
            cap_state=None,
        )

    # A cap reached on a research item stops the stage instead of failing item by item.
    with db_conn.cursor() as cur:
        cur.execute("UPDATE runs SET run_cap_usd = 0.01 WHERE id = %s", (run_id,))
    priced, _ = _compat("https://api.openai.com/v1", unit_cost_usd=Decimal("0.02"))
    with pytest.raises(budget.BudgetCapReached):
        research.process_feed_item(
            db_conn,
            workspace_id=ws_id,
            run_id=run_id,
            source_row={"name": "News", "role": "news"},
            item=ResearchRecord(
                headline="Lentes", source="News", url="https://news.example.com/cap", summary="s"
            ),
            extractor_adapter=FakeExtractor(),
            llm_adapter=priced,
        )


def test_brief_evidence_sweep_does_not_swallow_missing_cost(
    db_conn: psycopg.Connection[Any],
) -> None:
    import importlib

    from engine.contracts import ResearchRecord, resolve_research_profile
    from engine.integrations.fakes import FakeExtractor, FakeNewsSearch
    from tests.test_pipeline import _make_pipeline_run, _setup_test_workspace_and_campaign

    class _NoFactsExtractor(FakeExtractor):
        def extract(self, url: str, html: str | None = None) -> ResearchRecord:
            return super().extract(url, html).model_copy(update={"facts": []})

    class _NoFactsSearch(FakeNewsSearch):
        def search(self, *args: Any, **kwargs: Any) -> list[ResearchRecord]:
            return [r.model_copy(update={"facts": []}) for r in super().search(*args, **kwargs)]

    brief_mod = importlib.import_module("engine.strategy.brief")
    ws_id, user_id, camp_id = _setup_test_workspace_and_campaign(db_conn)
    run_id = _make_pipeline_run(db_conn, workspace_id=ws_id, campaign_id=camp_id, user_id=user_id)

    with pytest.raises(ValueError, match="usage.cost"):
        brief_mod._sync_evidence_sources(
            db_conn,
            opp_ctx={"workspace_id": ws_id, "run_id": run_id, "campaign_locale": "pt-BR"},
            opp_title="Lentes de contato",
            offline=False,
            adapters=brief_mod.BriefAdapters(
                llm_adapter=_no_cost_openrouter(),
                news_search_adapter=_NoFactsSearch(),
                extractor_adapter=_NoFactsExtractor(),
            ),
            profile=resolve_research_profile("deep"),
        )

    # The open-web sweep (no matching evidence sources) must re-raise it too.
    with pytest.raises(ValueError, match="usage.cost"):
        brief_mod._run_open_web_evidence_sweep(
            db_conn,
            workspace_id=ws_id,
            opp_title="Lentes de contato",
            locale="pt-BR",
            market="BR",
            search_port=_NoFactsSearch(),
            extractor_port=_NoFactsExtractor(),
            profile=resolve_research_profile("deep"),
            attach_cfg=brief_mod._EvidenceAttachmentConfig(
                run_id=run_id, llm_adapter=_no_cost_openrouter(), extract_facts=True
            ),
            cap_state={"capped": False},
        )


def test_cap_reached_mid_research_leaves_the_run_blocked(
    db_conn: psycopg.Connection[Any],
) -> None:
    from engine import pipeline
    from tests.test_pipeline import (
        _make_pipeline_run,
        _seed_test_feed_source,
        _setup_test_workspace_and_campaign,
    )

    ws_id, user_id, camp_id = _setup_test_workspace_and_campaign(db_conn)
    _seed_test_feed_source(db_conn, workspace_id=ws_id)  # research must reach an LLM call
    run_id = _make_pipeline_run(db_conn, workspace_id=ws_id, campaign_id=camp_id, user_id=user_id)
    with db_conn.cursor() as cur:
        cur.execute("UPDATE runs SET run_cap_usd = 0.01 WHERE id = %s", (run_id,))
    priced, _ = _compat("https://api.openai.com/v1", unit_cost_usd=Decimal("0.02"))

    run = pipeline.execute_run(
        db_conn, run_id, workspace_id=ws_id, offline=True, llm_adapter=priced
    )

    assert run["status"] == "blocked"
    assert db.list_events(db_conn, workspace_id=ws_id, event_type="run.failed") == []


def test_priced_rows_name_the_model_that_was_sent(
    db_conn: psycopg.Connection[Any],
) -> None:
    ws_id = _workspace(db_conn)
    plain, plain_instructor = _compat(
        "https://api.openai.com/v1", unit_cost_usd=Decimal("0.02"), default_model="gpt-x-mini"
    )
    _call(db_conn, ws_id, plain)
    staged, staged_instructor = _compat(
        "https://api.openai.com/v1",
        unit_cost_usd=Decimal("0.02"),
        default_model="gpt-x-mini",
        models_by_stage={"score": "gpt-x-score"},
    )
    _call(db_conn, ws_id, staged)

    sent = [
        plain_instructor.chat.completions.create.call_args.kwargs["model"],
        staged_instructor.chat.completions.create.call_args.kwargs["model"],
    ]
    rows = sorted(db.list_usage(db_conn, workspace_id=ws_id), key=lambda r: r["created_at"])
    assert sent == ["gpt-x-mini", "gpt-x-score"]
    assert [r["model"] for r in rows] == sent


def test_run_with_missing_provider_cost_fails(
    db_conn: psycopg.Connection[Any],
) -> None:
    from engine import pipeline
    from tests.test_pipeline import (
        _make_pipeline_run,
        _seed_test_feed_source,
        _setup_test_workspace_and_campaign,
    )

    ws_id, user_id, camp_id = _setup_test_workspace_and_campaign(db_conn)
    _seed_test_feed_source(db_conn, workspace_id=ws_id)
    run_id = _make_pipeline_run(db_conn, workspace_id=ws_id, campaign_id=camp_id, user_id=user_id)

    run = pipeline.execute_run(
        db_conn, run_id, workspace_id=ws_id, offline=True, llm_adapter=_no_cost_openrouter()
    )

    assert run["status"] == "failed"
    assert "usage.cost" in str(run["error"])
