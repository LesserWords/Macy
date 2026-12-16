"""Spend follow-ups from the #150 reviews (#152, ADR-016)."""

from __future__ import annotations

import socket
import uuid
from decimal import Decimal
from typing import Any
from unittest.mock import MagicMock, patch

import psycopg
import pytest

from engine import budget, db, safe_http, services
from engine.quality import claims as claims_mod
from tests.test_llm_cost_and_key_scope import (
    _DNS,
    _compat,
    _fake_dns,
    _Idea,
    _openrouter_completion,
)
from tests.test_mcp_spend import _seed_spend_workspace

_CLAIMS = ["Optical sales grew 18% in 2026.", "Contact lens sales fell 3% in 2026."]
_PASSAGES = ["In 2026, optical sales grew 18% nationwide."]
_VERDICT = {"verdict": "supported", "confidence": 0.9, "evidence_quote": "optical sales grew 18%"}


def _priced_claim_llm() -> tuple[Any, MagicMock]:
    adapter, instructor_client = _compat("https://api.openai.com/v1", unit_cost_usd=Decimal("0.02"))
    instructor_client.chat.completions.create.return_value = _VERDICT
    return adapter, instructor_client


def _jev_reply(monkeypatch: pytest.MonkeyPatch, answers: dict[str, Any], cost: str) -> None:
    response = MagicMock(status_code=200)
    response.json.return_value = {"answers": answers, "usage": {"cost": float(cost)}}
    monkeypatch.setattr(safe_http, "safe_request", lambda *_a, **_k: response)


def _verify_claims_rows(conn: psycopg.Connection[Any], ws_id: uuid.UUID) -> list[dict[str, Any]]:
    return [r for r in db.list_usage(conn, workspace_id=ws_id) if r["stage"] == "verify_claims"]


def test_priced_claim_check_without_a_run_checks_the_monthly_cap(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(socket, "getaddrinfo", _fake_dns(_DNS))
    ws = _seed_spend_workspace(
        db_conn, tag="norun", monthly_cap=Decimal("1.00"), run_cap=Decimal("1.00")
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
        cost_usd=Decimal("0.99"),
    )
    priced, instructor_client = _priced_claim_llm()

    with pytest.raises(budget.MonthlyCapReached):
        services.verify_claims(
            db_conn,
            workspace_id=ws["workspace_id"],
            user_id=ws["owner_id"],
            claims=_CLAIMS[:1],
            passages=_PASSAGES,
            llm_adapter=priced,
        )
    assert instructor_client.chat.completions.create.call_count == 0


def test_jev_cost_is_recorded_when_an_escalation_fails(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(socket, "getaddrinfo", _fake_dns(_DNS))
    ws = _seed_spend_workspace(db_conn, tag="jevfail")
    _jev_reply(monkeypatch, {}, "0.004")  # no confident answer: every claim escalates
    unpriced, _ = _compat("https://api.openai.com/v1")  # escalation refused: Unknown cost

    with pytest.raises(ValueError, match="Unknown cost"):
        services.verify_claims(
            db_conn,
            workspace_id=ws["workspace_id"],
            user_id=ws["owner_id"],
            claims=_CLAIMS[:1],
            passages=_PASSAGES,
            llm_adapter=unpriced,
            jev_api_key="jev-key",
        )
    rows = _verify_claims_rows(db_conn, ws["workspace_id"])
    assert [(r["model"], Decimal(str(r["cost_usd"]))) for r in rows] == [
        (claims_mod.JEV_MODEL, Decimal("0.004000"))
    ]


def test_verify_claims_summary_row_counts_only_its_own_verdicts(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(socket, "getaddrinfo", _fake_dns(_DNS))
    args: dict[str, Any] = {"claims": _CLAIMS, "passages": _PASSAGES}

    # Every claim judged by the LLM: no `deterministic` row claims them.
    ws = _seed_spend_workspace(db_conn, tag="llmonly")
    priced, _ = _priced_claim_llm()
    services.verify_claims(
        db_conn, workspace_id=ws["workspace_id"], user_id=ws["owner_id"], llm_adapter=priced, **args
    )
    rows = _verify_claims_rows(db_conn, ws["workspace_id"])
    assert sorted(r["vendor"] for r in rows) == ["custom", "custom"]

    # Jev answers the first claim; the LLM judges the second. The Jev row counts one claim.
    ws = _seed_spend_workspace(db_conn, tag="mixed")
    confident = {"type": "choice", "choice": "supported", "confidence": 0.95}
    _jev_reply(monkeypatch, {"claim_0": confident}, "0.004")
    priced, _ = _priced_claim_llm()
    services.verify_claims(
        db_conn,
        workspace_id=ws["workspace_id"],
        user_id=ws["owner_id"],
        llm_adapter=priced,
        jev_api_key="jev-key",
        **args,
    )
    rows = _verify_claims_rows(db_conn, ws["workspace_id"])
    summary = [
        (r["model"], Decimal(str(r["units"])), Decimal(str(r["cost_usd"])))
        for r in rows
        if r["vendor"] != "custom"
    ]
    assert summary == [(claims_mod.JEV_MODEL, Decimal(1), Decimal("0.004000"))]


def test_claim_escalation_rows_carry_the_draft(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    from tests.test_mcp_auth import _seed_workspace_fixture
    from tests.test_mcp_editorial_gate2 import _seed_full_brand_and_doc

    monkeypatch.setattr(socket, "getaddrinfo", _fake_dns(_DNS))
    ws = _seed_workspace_fixture(
        db_conn,
        tag="claims-entity",
        owner_email=f"entity-{uuid.uuid4().hex[:6]}@example.com",
        with_campaign=True,
    )
    seeded = _seed_full_brand_and_doc(db_conn, ws=ws, tag="ce1")
    brief = services.generate_brief(
        db_conn,
        workspace_id=ws["workspace_id"],
        opportunity_id=seeded["opportunity"]["id"],
        user_id=ws["owner_id"],
        offline=True,
    )
    draft = services.write_draft(
        db_conn,
        workspace_id=ws["workspace_id"],
        brief_id=brief["id"],
        user_id=ws["owner_id"],
        offline=True,
    )
    priced, _ = _priced_claim_llm()

    services.verify_claims(
        db_conn,
        workspace_id=ws["workspace_id"],
        user_id=ws["owner_id"],
        draft_id=draft["id"],
        llm_adapter=priced,
    )
    rows = [r for r in _verify_claims_rows(db_conn, ws["workspace_id"]) if r["vendor"] == "custom"]
    assert rows
    assert {(r["entity_type"], r["entity_id"]) for r in rows} == {("draft", draft["id"])}


def test_brief_hydration_at_the_run_cap_sends_no_priced_request(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    from engine import strategy
    from engine.contracts import ResearchRecord
    from engine.integrations.fakes import FakeExtractor
    from tests.test_m12_02_hydration_and_brief_depth import _seed_brief_env

    class _OkExtractor(FakeExtractor):
        def extract(self, url: str, html: str | None = None) -> ResearchRecord:
            record = super().extract(url, html)
            return record.model_copy(update={"raw": {"fetch_status": "ok"}})

    monkeypatch.setattr(socket, "getaddrinfo", _fake_dns(_DNS))
    env = _seed_brief_env(db_conn, research_depth="shallow", extraction_status="snippet_only")
    with db_conn.cursor() as cur:
        cur.execute("UPDATE runs SET run_cap_usd = 0.01 WHERE id = %s", (env["run_id"],))
    priced, instructor_client = _compat("https://api.openai.com/v1", unit_cost_usd=Decimal("0.02"))

    # Hydration keeps the fetched text without LLM enrichment; the brief's own priced call
    # is checked against the same cap and stops the brief there (ADR-016).
    with pytest.raises(budget.BudgetCapReached):
        strategy.brief(
            env["opportunity_id"],
            conn=db_conn,
            workspace_id=env["workspace_id"],
            actor_user_id=env["user_id"],
            offline=True,
            llm_adapter=priced,
            extractor_adapter=_OkExtractor(),
        )

    assert instructor_client.chat.completions.create.call_count == 0
    doc = db.get_document(db_conn, workspace_id=env["workspace_id"], document_id=env["document_id"])
    assert doc is not None
    meta = doc["meta"] or {}
    assert (meta.get("extraction_status"), meta.get("hydration_fallback")) == ("hydrated", False)
    # Two cap hits: hydration, then the brief's own call. The brief went on past hydration.
    cap_events = db.list_events(
        db_conn, workspace_id=env["workspace_id"], event_type="budget.cap_reached"
    )
    assert len(cap_events) == 2


def test_reports_real_cost_routes_to_the_provider_cost_path(
    db_conn: psycopg.Connection[Any],
) -> None:
    from engine.integrations.openrouter import OpenRouterLLM
    from engine.llm import structured_call
    from tests.test_llm_cost_and_key_scope import _workspace

    class _RealCostLLM:
        """Not an OpenRouterLLM subclass: only the flag says it reports a real cost."""

        reports_real_cost = True
        settings = OpenRouterLLM.Settings()

        def __init__(self) -> None:
            self.client = MagicMock()
            self.instructor_client = MagicMock()
            self.instructor_client.chat.completions.create_with_completion.return_value = (
                _Idea(topic="Lentes", score=90),
                _openrouter_completion("0.003", "gen-flag"),
            )

        def healthcheck(self) -> None:  # pragma: no cover - not called
            return None

        def complete(self, prompt: str, schema: type[Any] | None = None) -> dict[str, Any]:
            return {"topic": "Lentes", "score": 90}

    ws_id = _workspace(db_conn)
    structured_call(
        stage="score",
        model_cls=_Idea,
        prompt="Score topic",
        input="Lentes",
        workspace_id=ws_id,
        conn=db_conn,
        plugin=_RealCostLLM(),
    )
    rows = db.list_usage(db_conn, workspace_id=ws_id)
    assert [(r["generation_id"], Decimal(str(r["cost_usd"]))) for r in rows] == [
        ("gen-flag", Decimal("0.003000"))
    ]


def test_cap_reached_mid_score_leaves_the_run_blocked(
    db_conn: psycopg.Connection[Any],
) -> None:
    from engine import pipeline
    from engine.integrations.fakes import FakeLLM
    from engine.strategy import score
    from tests.test_pipeline import (
        _make_pipeline_run,
        _seed_test_feed_source,
        _setup_test_workspace_and_campaign,
    )

    ws_id, user_id, camp_id = _setup_test_workspace_and_campaign(db_conn)
    _seed_test_feed_source(db_conn, workspace_id=ws_id)
    run_id = _make_pipeline_run(db_conn, workspace_id=ws_id, campaign_id=camp_id, user_id=user_id)

    def _cap(*_args: Any, **_kwargs: Any) -> Any:
        budget.check_run_budget(  # the real guard moves the run to blocked(cap_reached)
            db_conn,
            workspace_id=ws_id,
            run_id=run_id,
            run_cap_usd=Decimal("0.01"),
            estimated_cost=Decimal("0.02"),
        )

    with patch.object(score, "score_record", side_effect=_cap):
        run = pipeline.execute_run(
            db_conn, run_id, workspace_id=ws_id, offline=True, llm_adapter=FakeLLM()
        )

    assert run["status"] == "blocked"
    assert db.list_events(db_conn, workspace_id=ws_id, event_type="run.completed") == []


def test_verify_claims_refuses_a_run_outside_the_workspace(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(socket, "getaddrinfo", _fake_dns(_DNS))
    ws = _seed_spend_workspace(db_conn, tag="ownrun")
    other = _seed_spend_workspace(db_conn, tag="otherrun")
    priced, instructor_client = _priced_claim_llm()

    with pytest.raises(Exception) as raised:  # noqa: PT011 - the type is asserted below
        services.verify_claims(
            db_conn,
            workspace_id=ws["workspace_id"],
            user_id=ws["owner_id"],
            claims=_CLAIMS[:1],
            passages=_PASSAGES,
            run_id=other["run_id"],
            llm_adapter=priced,
        )
    assert instructor_client.chat.completions.create.call_count == 0
    assert isinstance(raised.value, ValueError)
    assert "not found" in str(raised.value)


@pytest.mark.parametrize("reply", ["no_cost", "bad_json", "bad_cost", "negative_cost"])
def test_jev_reply_without_cost_is_estimated_and_stops(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch, reply: str
) -> None:
    ws = _seed_spend_workspace(db_conn, tag=f"jev-{reply.replace('_', '-')}")
    response = MagicMock(status_code=200)
    usage = {"no_cost": {}, "bad_cost": {"cost": "n/a"}, "negative_cost": {"cost": -1.0}}
    if reply == "bad_json":
        response.json.side_effect = ValueError("Expecting value")
    else:
        response.json.return_value = {"answers": {}, "usage": usage[reply]}
    monkeypatch.setattr(safe_http, "safe_request", lambda *_a, **_k: response)

    from engine.llm import UnknownLLMCost

    with pytest.raises(UnknownLLMCost, match="usage.cost"):
        services.verify_claims(
            db_conn,
            workspace_id=ws["workspace_id"],
            user_id=ws["owner_id"],
            claims=_CLAIMS[:1],
            passages=_PASSAGES,
            jev_api_key="jev-key",
        )
    rows = _verify_claims_rows(db_conn, ws["workspace_id"])
    assert [(r["model"], Decimal(str(r["cost_usd"]))) for r in rows] == [
        (claims_mod.JEV_MODEL, Decimal("0.010000"))
    ]


def test_registered_llm_plugin_without_a_price_is_refused(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    from engine.integrations import registry
    from engine.llm import UnknownLLMCost, structured_call
    from tests.test_llm_cost_and_key_scope import _workspace

    class _ThirdPartyLLM:
        """An entry-point plugin that is neither openai_compat nor reports a real cost."""

        calls = 0

        def healthcheck(self) -> None:  # pragma: no cover - not called
            return None

        def complete(self, prompt: str, schema: type[Any] | None = None) -> dict[str, Any]:
            type(self).calls += 1
            return {"topic": "Lentes", "score": 90}

    monkeypatch.setattr(
        registry, "discover_plugins", lambda port=None: {"llm": {"thirdparty": _ThirdPartyLLM}}
    )
    with pytest.raises(UnknownLLMCost):
        structured_call(
            stage="score",
            model_cls=_Idea,
            prompt="Score topic",
            input="Lentes",
            workspace_id=_workspace(db_conn),
            conn=db_conn,
            plugin=_ThirdPartyLLM(),
        )
    assert _ThirdPartyLLM.calls == 0
