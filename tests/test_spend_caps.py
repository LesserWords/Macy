"""Caps on the provider-cost path and priced plugins without a call counter (#162, ADR-016)."""

from __future__ import annotations

import http.client
import socket
import urllib.error
from decimal import Decimal
from types import SimpleNamespace
from typing import Any
from unittest.mock import MagicMock

import psycopg
import pytest

from engine import budget, db, safe_http, services
from engine.integrations.fakes import FakeLLM
from engine.integrations.openrouter import OpenRouterLLM
from engine.llm import UnknownLLMCost, _llm_plugin_classes, structured_call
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


def test_llm_plugin_discovery_is_cached(monkeypatch: pytest.MonkeyPatch) -> None:
    from engine.integrations import registry

    real = registry.discover_plugins
    scans = [0]

    def _counting(port: str | None = None) -> Any:
        scans[0] += 1
        return real(port)

    monkeypatch.setattr(registry, "discover_plugins", _counting)
    _llm_plugin_classes.cache_clear()
    _call(_openrouter("0.001"))
    _call(_openrouter("0.001"))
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
