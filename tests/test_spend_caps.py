"""Caps on the provider-cost path and priced plugins without a call counter (#162, ADR-016)."""

from __future__ import annotations

import http.client
import socket
import urllib.error
import uuid
from decimal import Decimal
from types import SimpleNamespace
from typing import Any
from unittest.mock import MagicMock

import psycopg
import pytest

from engine import budget, db, safe_http, services
from engine.integrations.fakes import FakeLLM
from engine.integrations.openrouter import OpenRouterLLM
from engine.llm import UnknownLLMCost, UnmeteredLLMCall, _llm_plugin_classes, structured_call
from engine.quality import claims as claims_mod
from tests.test_llm_cost_and_key_scope import (
    _DNS,
    _fake_dns,
    _Idea,
    _openrouter_completion,
    _workspace,
)
from tests.test_mcp_spend import _seed_spend_workspace
from tests.test_spend_followups import _jev_reply, _priced_claim_llm, _verify_claims_rows

_VERDICT = {"verdict": "supported", "confidence": 0.9, "evidence_quote": "optical sales grew 18%"}


def _call(adapter: Any, conn: psycopg.Connection[Any] | None = None, **ids: Any) -> _Idea:
    return structured_call(
        stage="score",
        model_cls=_Idea,
        prompt="Score topic",
        input="Lentes",
        conn=conn,
        plugin=adapter,
        **ids,
    )


def _openrouter(cost: str | None, prompt_tokens: int = 5, completion_tokens: int = 5) -> Any:
    completion = _openrouter_completion(cost)
    completion.usage.prompt_tokens = prompt_tokens
    completion.usage.completion_tokens = completion_tokens
    instructor_client = MagicMock()
    instructor_client.chat.completions.create_with_completion.side_effect = lambda **kw: (
        kw["response_model"](**_VERDICT)
        if "verdict" in kw["response_model"].model_fields
        else kw["response_model"](topic="Lentes", score=90),
        completion,
    )
    return OpenRouterLLM(client=MagicMock(), instructor_client=instructor_client)


def test_provider_cost_requests_stop_at_the_monthly_cap(
    db_conn: psycopg.Connection[Any],
) -> None:
    ws = _seed_spend_workspace(
        db_conn, tag="orcap", monthly_cap=Decimal("1.00"), run_cap=Decimal("1.00")
    )
    db.record_usage(
        db_conn,
        workspace_id=ws["workspace_id"],
        run_id=None,
        stage="score",
        kind="llm",
        vendor="openrouter",
        model="m",
        units=Decimal(1),
        cost_usd=Decimal("0.995"),
    )
    adapter = _openrouter("0.003")
    sent = adapter.instructor_client.chat.completions.create_with_completion

    # Three claims escalate one by one; the third request would start past the cap.
    with pytest.raises(budget.MonthlyCapReached):
        services.verify_claims(
            db_conn,
            workspace_id=ws["workspace_id"],
            user_id=ws["owner_id"],
            claims=[
                "Optical sales grew 18% in 2026.",
                "Lens sales grew 9% in 2026.",
                "Frame sales fell 2% in 2026.",
            ],
            passages=["In 2026, optical sales grew 18% nationwide."],
            llm_adapter=adapter,
        )
    assert sent.call_count == 2


def test_priced_plugin_without_a_call_counter_is_charged(
    db_conn: psycopg.Connection[Any],
) -> None:
    class _PricedPlugin:
        """Declares a price but keeps no `calls_made` counter."""

        def call_cost_usd(self) -> Decimal:
            return Decimal("0.02")

        def healthcheck(self) -> None:  # pragma: no cover - not called
            return None

        def complete(self, prompt: str, schema: type[Any] | None = None) -> dict[str, Any]:
            return {"topic": "Lentes", "score": 90}

    ws_id = _workspace(db_conn)
    _call(_PricedPlugin(), db_conn, workspace_id=ws_id)
    costs = [Decimal(str(r["cost_usd"])) for r in db.list_usage(db_conn, workspace_id=ws_id)]
    assert costs == [Decimal("0.02")]


def test_only_the_fake_llm_runs_without_a_price() -> None:
    class _Wrapper:
        """Not a FakeLLM and not registered: a wrapper or factory product with no price."""

        calls = 0

        def healthcheck(self) -> None:  # pragma: no cover - not called
            return None

        def complete(self, prompt: str, schema: type[Any] | None = None) -> dict[str, Any]:
            type(self).calls += 1
            return {"topic": "Lentes", "score": 90}

    class _FakeSubclass(FakeLLM):
        def complete(self, prompt: str, schema: type[Any] | None = None) -> dict[str, Any]:
            return {"topic": "Lentes", "score": 90}

    assert _call(_FakeSubclass()) == _Idea(topic="Lentes", score=90)
    with pytest.raises(UnknownLLMCost):
        _call(_Wrapper())
    assert _Wrapper.calls == 0


def test_llm_plugin_discovery_is_cached(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    from engine.integrations import registry

    real = registry.discover_plugins
    scans = [0]

    def _counting(port: str | None = None) -> Any:
        scans[0] += 1
        return real(port)

    monkeypatch.setattr(registry, "discover_plugins", _counting)
    ws_id = _workspace(db_conn)
    _llm_plugin_classes.cache_clear()
    _call(_openrouter("0.001"), db_conn, workspace_id=ws_id)
    _call(_openrouter("0.001"), db_conn, workspace_id=ws_id)
    assert scans[0] == 1


def test_missing_cost_estimate_scales_with_tokens(
    db_conn: psycopg.Connection[Any],
) -> None:
    ws_id = _workspace(db_conn)
    with pytest.raises(UnknownLLMCost):
        _call(
            _openrouter(None, prompt_tokens=600, completion_tokens=400), db_conn, workspace_id=ws_id
        )
    rows = db.list_usage(db_conn, workspace_id=ws_id)
    # 1,000 tokens at the US$ 150 per million ceiling, above the US$ 0.01 floor.
    assert [Decimal(str(r["cost_usd"])) for r in rows] == [Decimal("0.150000")]


def test_capped_call_on_a_finished_run_keeps_its_status(
    db_conn: psycopg.Connection[Any],
) -> None:
    ws = _seed_spend_workspace(db_conn, tag="donecap", run_cap=Decimal("0.01"))
    ws_id, run_id = ws["workspace_id"], ws["run_id"]
    db.update_run_status(
        db_conn, workspace_id=ws_id, run_id=run_id, expected_status=None, new_status="completed"
    )
    db.record_usage(
        db_conn,
        workspace_id=ws_id,
        run_id=run_id,
        stage="write",
        kind="llm",
        vendor="openrouter",
        model="m",
        units=Decimal(1),
        cost_usd=Decimal("0.01"),
    )
    # A later stage (writer, evaluate) still uses the finished discovery run.
    with pytest.raises(budget.BudgetCapReached):
        _call(_openrouter("0.001"), db_conn, workspace_id=ws_id, run_id=run_id)
    run = db.get_run(db_conn, workspace_id=ws_id, run_id=run_id)
    assert run is not None
    assert run["status"] == "completed"
    assert db.list_events(db_conn, workspace_id=ws_id, event_type="budget.cap_reached")


class _SchemaRejected(Exception):
    """Instructor gave up on the schema; its failed attempts were billed."""

    def __init__(self, completion: Any) -> None:
        super().__init__("schema rejected")
        self.failed_attempts = [SimpleNamespace(completion=completion, exception=ValueError())]


def test_json_fallback_is_not_sent_past_the_monthly_cap(
    db_conn: psycopg.Connection[Any],
) -> None:
    ws = _seed_spend_workspace(
        db_conn, tag="fbcap", monthly_cap=Decimal("1.00"), run_cap=Decimal("1.00")
    )
    db.record_usage(
        db_conn,
        workspace_id=ws["workspace_id"],
        run_id=None,
        stage="score",
        kind="llm",
        vendor="openrouter",
        model="m",
        units=Decimal(1),
        cost_usd=Decimal("0.995"),
    )
    adapter = _openrouter("0.01")
    adapter.instructor_client.chat.completions.create_with_completion.side_effect = _SchemaRejected(
        _openrouter_completion("0.01")
    )
    # The billed failed attempts reach the cap, so the JSON fallback is not sent.
    with pytest.raises(budget.MonthlyCapReached):
        _call(adapter, db_conn, workspace_id=ws["workspace_id"])
    assert adapter.client.chat.completions.create.call_count == 0


def test_provider_cost_request_stops_at_the_run_cap(
    db_conn: psycopg.Connection[Any],
) -> None:
    ws = _seed_spend_workspace(db_conn, tag="runcap", run_cap=Decimal("0.01"))
    ws_id, run_id = ws["workspace_id"], ws["run_id"]
    db.update_run_status(
        db_conn, workspace_id=ws_id, run_id=run_id, expected_status=None, new_status="running"
    )
    db.record_usage(
        db_conn,
        workspace_id=ws_id,
        run_id=run_id,
        stage="score",
        kind="llm",
        vendor="openrouter",
        model="m",
        units=Decimal(1),
        cost_usd=Decimal("0.01"),
    )
    adapter = _openrouter("0.001")
    with pytest.raises(budget.BudgetCapReached):
        _call(adapter, db_conn, workspace_id=ws_id, run_id=run_id)
    run = db.get_run(db_conn, workspace_id=ws_id, run_id=run_id)
    assert run is not None
    assert (run["status"], run["blocked_reason"]) == ("blocked", "cap_reached")
    assert adapter.instructor_client.chat.completions.create_with_completion.call_count == 0


def test_jev_cost_counts_before_the_first_escalation(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(socket, "getaddrinfo", _fake_dns(_DNS))
    ws = _seed_spend_workspace(
        db_conn, tag="jevcap", monthly_cap=Decimal("1.00"), run_cap=Decimal("1.00")
    )
    db.record_usage(
        db_conn,
        workspace_id=ws["workspace_id"],
        run_id=None,
        stage="score",
        kind="llm",
        vendor="custom",
        model="m",
        units=Decimal(1),
        cost_usd=Decimal("0.97"),
    )
    _jev_reply(monkeypatch, {}, "0.03")  # no confident answer: both claims escalate
    priced, instructor_client = _priced_claim_llm()  # US$ 0.02 per request

    # Jev took spend to the cap (0.97 + 0.03), so no escalation starts.
    with pytest.raises(budget.MonthlyCapReached):
        services.verify_claims(
            db_conn,
            workspace_id=ws["workspace_id"],
            user_id=ws["owner_id"],
            claims=["Optical sales grew 18% in 2026.", "Lens sales fell 3% in 2026."],
            passages=["In 2026, optical sales grew 18% nationwide."],
            llm_adapter=priced,
            jev_api_key="jev-key",
        )
    assert instructor_client.chat.completions.create.call_count == 0


def _jev_status(code: int) -> Any:
    response = MagicMock(status_code=code)
    return lambda *_a, **_k: response


def _jev_raises(exc: Exception) -> Any:
    def _request(*_a: Any, **_k: Any) -> Any:
        raise exc

    return _request


@pytest.mark.parametrize(
    ("request_fn", "error", "billed"),
    [
        (_jev_raises(TimeoutError("read timed out")), TimeoutError, True),
        (_jev_raises(urllib.error.URLError(TimeoutError())), urllib.error.URLError, True),
        (_jev_raises(ConnectionResetError()), ConnectionResetError, True),
        (_jev_raises(http.client.IncompleteRead(b"")), http.client.IncompleteRead, True),
        (
            _jev_raises(safe_http.ResponseTooLargeError("too large")),
            safe_http.ResponseTooLargeError,
            True,
        ),
        (_jev_status(503), RuntimeError, True),
        (_jev_status(401), RuntimeError, False),
        (
            _jev_raises(urllib.error.URLError(ConnectionRefusedError())),
            urllib.error.URLError,
            False,
        ),
    ],
    ids=[
        "timeout",
        "connect-timeout",
        "reset",
        "incomplete-read",
        "too-large",
        "5xx",
        "4xx",
        "refused",
    ],
)
def test_jev_request_that_may_be_billed_is_recorded(
    db_conn: psycopg.Connection[Any],
    monkeypatch: pytest.MonkeyPatch,
    request_fn: Any,
    error: type[Exception],
    billed: bool,
) -> None:
    ws = _seed_spend_workspace(db_conn, tag="jeverr")
    monkeypatch.setattr(safe_http, "safe_request", request_fn)
    with pytest.raises(error):
        services.verify_claims(
            db_conn,
            workspace_id=ws["workspace_id"],
            user_id=ws["owner_id"],
            claims=["Optical sales grew 18% in 2026."],
            passages=["In 2026, optical sales grew 18% nationwide."],
            jev_api_key="jev-key",
        )
    rows = _verify_claims_rows(db_conn, ws["workspace_id"])
    if not billed:  # rejected or never sent: the provider does no work
        assert rows == []
        return
    # The server may have done the work: the row keeps the ceiling estimate, never US$ 0.
    assert [r["model"] for r in rows] == [claims_mod.JEV_MODEL]
    assert Decimal(str(rows[0]["cost_usd"])) >= Decimal("0.01")


# --- #171: the `*_with_prompt` helpers are capped and ledgered ----------------------------


class _PricedFakeLLM(FakeLLM):
    """The fake LLM's replies at US$ 0.02 a request, like a remote endpoint."""

    def __init__(self) -> None:
        super().__init__()
        self.sent = 0

    def call_cost_usd(self) -> Decimal:
        return Decimal("0.02")

    def complete(self, prompt: str, schema: type[Any] | None = None) -> dict[str, Any]:
        self.sent += 1
        return super().complete(prompt, schema)


def _score_with_prompt(adapter: Any, **ledger: Any) -> Any:
    from engine.strategy.score import score_record_with_prompt

    record = {"headline": "Lentes", "summary": "Novas lentes fotossensíveis."}
    return score_record_with_prompt(record, llm_adapter=adapter, **ledger)


def _brief_with_prompt(adapter: Any, **ledger: Any) -> Any:
    from pathlib import Path

    import yaml

    from engine.strategy import synthesize_brief_with_prompt

    return synthesize_brief_with_prompt(
        opportunity={"title": "Lentes", "angle": "Guia", "funnel_stage": "mofu"},
        evidence_documents=[],
        keywords=[{"keyword": "lentes"}],
        brand_profile=yaml.safe_load(Path("fixtures/seed_example.yaml").read_text("utf-8")),
        llm_adapter=adapter,
        **ledger,
    )


def _seed_brand() -> dict[str, Any]:
    from pathlib import Path

    import yaml

    return dict(yaml.safe_load(Path("fixtures/seed_example.yaml").read_text("utf-8")))


_EVAL_DRAFT = {
    "title": "Gestao de estoque otica na pratica",
    "meta_description": (
        "Aprenda gestao de estoque otica com rotina clara de indicadores e compras "
        "para manter armacoes saudaveis sem capital parado na loja."
    ),
    "slug": "gestao-de-estoque-otica-pratica",
    "body_md": (
        "# Gestao de estoque otica na pratica\n\n"
        "Aplicar gestao de estoque otica organiza compras semanais.\n\n"
        "## Giro e cobertura\n\nAcompanhar o giro mensal evita excessos."
    ),
    "faq": [{"question": "O que acompanhar?", "answer": "Giro mensal de categorias."}],
    "cta": {"headline": "Checklist", "body": "Baixe o checklist.", "button_text": "Baixar"},
    "claims": [],
}


def _write_with_prompt(adapter: Any, **ledger: Any) -> Any:
    from engine.production.writer import write_draft_with_prompt

    brief = {
        "topic": "Lentes",
        "target_audience": "Gestores de otica",
        "primary_keyword": "lentes",
        "angle": "Guia",
        "outline": ["Introducao"],
        "required_facts": [],
        "cta_goal": "Agendar visita",
    }
    return write_draft_with_prompt(
        brief=brief,
        evidence_documents=[],
        brand_profile=_seed_brand(),
        llm_adapter=adapter,
        **ledger,
    )


def _rewrite_with_prompt(adapter: Any, **ledger: Any) -> Any:
    from engine.production.rewrite import rewrite_draft

    return rewrite_draft(_EVAL_DRAFT, primary_keyword="estoque", llm_adapter=adapter, **ledger)


def _evaluate_with_prompt(adapter: Any, **ledger: Any) -> Any:
    from engine.quality import evaluate

    return evaluate(_EVAL_DRAFT, llm_adapter=adapter, **ledger)


def _prompt_version(call: Any) -> str:
    from engine.production.rewrite import get_rewrite_prompt_and_version
    from engine.production.writer import get_write_prompt_and_version
    from engine.quality.evaluate import get_evaluate_prompt_and_version
    from engine.strategy.brief import get_brief_prompt_and_version
    from engine.strategy.score import get_score_prompt_and_version

    versions = {
        _score_with_prompt: get_score_prompt_and_version,
        _brief_with_prompt: get_brief_prompt_and_version,
        _write_with_prompt: get_write_prompt_and_version,
        _rewrite_with_prompt: get_rewrite_prompt_and_version,
        _evaluate_with_prompt: get_evaluate_prompt_and_version,
    }
    return versions[call]()[1]


_WITH_PROMPT = [
    pytest.param(_score_with_prompt, "score", id="score"),
    pytest.param(_brief_with_prompt, "brief", id="brief"),
    pytest.param(_write_with_prompt, "write", id="write"),
    pytest.param(_rewrite_with_prompt, "write", id="rewrite"),
    pytest.param(_evaluate_with_prompt, "evaluate", id="evaluate"),
]
# Offline helpers that fall back to the free fake LLM when no adapter or connection is given.
_FREE_BY_DEFAULT = {_rewrite_with_prompt, _evaluate_with_prompt}


@pytest.mark.parametrize(("call", "stage"), _WITH_PROMPT)
def test_with_prompt_helper_refuses_a_priced_call_without_a_ledger(
    db_conn: psycopg.Connection[Any], call: Any, stage: str
) -> None:
    from engine.llm import UnmeteredLLMCall

    del stage  # only the ledger tests below check it
    adapter = _PricedFakeLLM()
    with pytest.raises(UnmeteredLLMCall):
        call(adapter)
    with pytest.raises(UnmeteredLLMCall):  # a connection without a workspace
        call(adapter, conn=db_conn)
    if call in _FREE_BY_DEFAULT:
        assert call(None) is not None
    else:
        with pytest.raises(UnmeteredLLMCall):  # the default (provider-cost) adapter too
            call(None)
    assert adapter.sent == 0
    assert call(FakeLLM()) is not None  # a free fake call needs no ledger


@pytest.mark.parametrize(("call", "stage"), _WITH_PROMPT)
def test_with_prompt_helper_is_refused_at_the_monthly_cap(
    db_conn: psycopg.Connection[Any], call: Any, stage: str
) -> None:
    ws = _seed_spend_workspace(
        db_conn, tag=f"wp{stage}", monthly_cap=Decimal("1.00"), run_cap=Decimal("1.00")
    )
    db.record_usage(
        db_conn,
        workspace_id=ws["workspace_id"],
        run_id=None,
        stage=stage,
        kind="llm",
        vendor="custom",
        model="m",
        units=Decimal(1),
        cost_usd=Decimal("0.995"),
    )
    adapter = _PricedFakeLLM()
    with pytest.raises(budget.MonthlyCapReached):
        call(adapter, conn=db_conn, workspace_id=ws["workspace_id"], run_id=ws["run_id"])
    assert adapter.sent == 0
    rows = db.list_usage(db_conn, workspace_id=ws["workspace_id"])
    # The refused call keeps its US$ 0 error row, as every refused `structured_call` does.
    got = [(r["stage"], r["run_id"], Decimal(str(r["cost_usd"]))) for r in rows]
    assert sorted(got, key=lambda row: row[2]) == [
        (stage, ws["run_id"], Decimal("0")),
        (stage, None, Decimal("0.995")),
    ]


@pytest.mark.parametrize(("call", "stage"), _WITH_PROMPT)
def test_with_prompt_helper_refuses_a_run_outside_the_workspace(
    db_conn: psycopg.Connection[Any], call: Any, stage: str
) -> None:
    from engine.llm import UnmeteredLLMCall

    ws = _seed_spend_workspace(db_conn, tag=f"wr{stage}")
    other = _seed_spend_workspace(db_conn, tag=f"wo{stage}")
    adapter = _PricedFakeLLM()
    with pytest.raises(UnmeteredLLMCall):  # its ledger row would fail the run foreign key
        call(adapter, conn=db_conn, workspace_id=ws["workspace_id"], run_id=other["run_id"])
    assert adapter.sent == 0
    assert db.list_usage(db_conn, workspace_id=ws["workspace_id"]) == []


@pytest.mark.parametrize(("call", "stage"), _WITH_PROMPT)
def test_with_prompt_helper_writes_one_ledger_row(
    db_conn: psycopg.Connection[Any], call: Any, stage: str
) -> None:
    ws = _seed_spend_workspace(db_conn, tag=f"wl{stage}")
    adapter = _PricedFakeLLM()
    call(adapter, conn=db_conn, workspace_id=ws["workspace_id"], run_id=ws["run_id"])
    rows = db.list_usage(db_conn, workspace_id=ws["workspace_id"])
    assert adapter.sent == 1
    assert [
        (r["stage"], r["run_id"], r["vendor"], r["prompt_version"], Decimal(str(r["cost_usd"])))
        for r in rows
    ] == [(stage, ws["run_id"], "custom", _prompt_version(call), Decimal("0.02"))]


@pytest.mark.parametrize(("call", "stage"), _WITH_PROMPT)
def test_with_prompt_helper_records_a_call_without_a_run(
    db_conn: psycopg.Connection[Any], call: Any, stage: str
) -> None:
    ws = _seed_spend_workspace(db_conn, tag=f"wn{stage}")
    call(_PricedFakeLLM(), conn=db_conn, workspace_id=ws["workspace_id"])
    rows = db.list_usage(db_conn, workspace_id=ws["workspace_id"])
    assert [(r["stage"], r["run_id"], Decimal(str(r["cost_usd"]))) for r in rows] == [
        (stage, None, Decimal("0.02"))
    ]


class _PricedIdeaLLM(_PricedFakeLLM):
    def complete(self, prompt: str, schema: type[Any] | None = None) -> dict[str, Any]:
        self.sent += 1
        return {"topic": "Lentes", "score": 90}


def test_structured_call_refuses_a_priced_adapter_without_a_ledger(
    db_conn: psycopg.Connection[Any],
) -> None:
    adapter = _PricedIdeaLLM()
    with pytest.raises(UnmeteredLLMCall):
        _call(adapter)
    with pytest.raises(UnmeteredLLMCall):  # a connection without a workspace
        _call(adapter, db_conn)
    assert adapter.sent == 0


@pytest.mark.parametrize(
    "ids",
    [{}, {"conn": MagicMock()}, {"workspace_id": uuid.uuid4()}],
    ids=["neither", "connection_only", "workspace_only"],
)
def test_structured_call_refuses_a_provider_cost_adapter_without_a_ledger(
    ids: dict[str, Any],
) -> None:
    adapter = _openrouter("0.003")
    with pytest.raises(UnmeteredLLMCall):
        _call(adapter, **ids)
    adapter.instructor_client.chat.completions.create_with_completion.assert_not_called()


def _stateless_sources(tmp_path: Any, monkeypatch: pytest.MonkeyPatch) -> tuple[Any, Any]:
    from pathlib import Path

    from engine import config
    from engine.integrations import openrouter as openrouter_mod
    from tests.test_m11_03_adapt_surfaces import (
        _sample_markdown_with_source,
        _write_vertical_fixture,
    )

    fixture = _write_vertical_fixture(tmp_path)
    monkeypatch.setattr(
        config,
        "get_packs_roots",
        lambda explicit_base=None: (
            [tmp_path / "packs"] if explicit_base is None else [Path(explicit_base)]
        ),
    )
    src_file = tmp_path / "source.md"
    src_file.write_text(_sample_markdown_with_source(), encoding="utf-8")
    # A priced OpenRouter stand-in: proves no request is sent (and was sent before #194).
    adapter = _PricedFakeLLM()
    priced = MagicMock(side_effect=lambda _settings: adapter)
    priced.Settings = openrouter_mod.OpenRouterLLM.Settings
    monkeypatch.setattr(openrouter_mod, "OpenRouterLLM", priced)
    monkeypatch.setenv("OPENROUTER_API_KEY", "or-test-key")
    return (src_file, fixture), adapter


def test_stateless_adapt_refuses_a_priced_llm(
    tmp_path: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    from engine.llm import UnmeteredLLMCall

    (src_file, fixture), adapter = _stateless_sources(tmp_path, monkeypatch)
    with pytest.raises(UnmeteredLLMCall, match="workspace"):
        services.adapt_draft_stateless(
            file_path=src_file,
            brand_fixture=fixture,
            industry_pack="specialty-retail",
            offline=False,
            deterministic_only=True,
        )
    assert adapter.sent == 0


def test_cli_stateless_adapt_refuses_a_priced_llm(
    tmp_path: Any, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from engine import cli

    (src_file, fixture), adapter = _stateless_sources(tmp_path, monkeypatch)
    argv = ["adapt-draft", "--file", str(src_file), "--stateless", "--deterministic-only"]
    code = cli.main([*argv, "--brand-fixture", str(fixture), "--industry-pack", "specialty-retail"])
    assert code == 1
    assert "workspace" in capsys.readouterr().err
    assert adapter.sent == 0


def test_stateless_mcp_adapt_refuses_a_priced_llm(
    tmp_path: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    from engine.mcp.server import create_mcp_server
    from tests.test_mcp_research_gate1 import _call_mcp_tool

    (src_file, fixture), adapter = _stateless_sources(tmp_path, monkeypatch)
    bundle = create_mcp_server(stateless=True, transport="stdio")
    args = {
        "workspace_id": "00000000-0000-4000-8000-000000000001",
        "file_path": str(src_file),
        "brand_fixture": str(fixture),
        "industry_pack": "specialty-retail",
    }
    assert _call_mcp_tool(bundle, "macy_adapt_draft", args)["error"] == "INVALID_STATE"
    assert adapter.sent == 0
    assert _call_mcp_tool(bundle, "macy_adapt_draft", {**args, "offline": True})["stateless"]
