"""Keyword-path defects from ADR-049: task pricing, pre-score ledger, cache key, phrases (#129)."""

from __future__ import annotations

import json
import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

import psycopg
import pytest
from pydantic import ValidationError

from engine import budget, db, services
from engine.contracts import KeywordData
from engine.integrations.autocomplete_keywords import AutocompleteKeywordProvider
from engine.integrations.config import set_workspace_integration
from engine.integrations.dataforseo import DataForSEOKeywordProvider
from engine.integrations.fakes import FakeLLM
from engine.safe_http import SafeResponse
from engine.seo import keywords_for
from engine.strategy import score
from engine.strategy.brief import get_brief_prompt_and_version
from tests.test_brief import _setup_approved_opportunity_env
from tests.test_m12_01_theme_pool_discovery import _make_run, _seed_workspace_campaign_owner
from tests.test_seo import _seed_test_run, _seed_test_workspace_and_campaign

TASK_PRICE = Decimal("0.09")


class _Http:
    """Counts DataForSEO requests and answers each with one keyword row."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self.calls = 0
        monkeypatch.setattr("engine.integrations.dataforseo.safe_request", self._request)

    def _request(self, *_args: Any, json_data: Any = None, **_kwargs: Any) -> SafeResponse:
        self.calls += 1
        terms = json_data[0]["keywords"] if json_data else []
        rows = [{"keyword": t, "search_volume": 500, "cpc": 0.4} for t in terms]
        body = json.dumps({"tasks": [{"result": rows}]}).encode("utf-8")
        return SafeResponse(status_code=200, headers={}, content=body)


def _ledger(conn: psycopg.Connection[Any], ws_id: uuid.UUID) -> list[dict[str, Any]]:
    return [r for r in db.list_usage(conn, workspace_id=ws_id) if r["vendor"] == "dataforseo"]


# --- Defect 1: DataForSEO bills per task, not per keyword -------------------------------------


def test_default_price_is_one_live_task() -> None:
    assert DataForSEOKeywordProvider.Settings().unit_cost_usd == TASK_PRICE


def test_zero_price_is_refused() -> None:
    with pytest.raises(ValidationError):
        DataForSEOKeywordProvider.Settings(unit_cost_usd=Decimal("0"))


def test_five_terms_are_billed_as_one_task(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    ws_id, _camp, _user = _seed_test_workspace_and_campaign(db_conn)
    http = _Http(monkeypatch)
    terms = [f"termo {i}" for i in range(5)]

    DataForSEOKeywordProvider().lookup(
        terms, locale="pt-BR", market="br", conn=db_conn, workspace_id=ws_id
    )

    rows = _ledger(db_conn, ws_id)
    assert http.calls == 1
    assert [(r["units"], r["cost_usd"]) for r in rows] == [(Decimal("5"), TASK_PRICE)]


def test_run_cap_is_checked_against_the_task_price(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    ws_id, camp_id, _user = _seed_test_workspace_and_campaign(db_conn)
    run_id = _seed_test_run(db_conn, workspace_id=ws_id, campaign_id=camp_id)
    db_conn.execute("UPDATE runs SET run_cap_usd = 0.05 WHERE id = %s", (run_id,))
    db_conn.commit()
    http = _Http(monkeypatch)

    with pytest.raises(budget.BudgetCapReached):
        DataForSEOKeywordProvider().lookup(
            ["lentes"],
            locale="pt-BR",
            market="br",
            conn=db_conn,
            workspace_id=ws_id,
            run_id=run_id,
        )

    assert http.calls == 0
    assert _ledger(db_conn, ws_id) == []


def test_each_task_of_a_large_batch_checks_the_cap_first(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    ws_id, camp_id, _user = _seed_test_workspace_and_campaign(db_conn)
    run_id = _seed_test_run(db_conn, workspace_id=ws_id, campaign_id=camp_id)
    db_conn.execute("UPDATE runs SET run_cap_usd = 0.10 WHERE id = %s", (run_id,))
    db_conn.commit()
    http = _Http(monkeypatch)
    terms = [f"termo {i}" for i in range(1001)]

    with pytest.raises(budget.BudgetCapReached):
        DataForSEOKeywordProvider().lookup(
            terms,
            locale="pt-BR",
            market="br",
            conn=db_conn,
            workspace_id=ws_id,
            run_id=run_id,
        )

    rows = _ledger(db_conn, ws_id)
    assert http.calls == 1
    assert [(r["units"], r["cost_usd"]) for r in rows] == [(Decimal("1000"), TASK_PRICE)]


# --- Defect 2: deep pre-score is cached, ledgered and capped ----------------------------------


def _titles() -> list[str]:
    tag = uuid.uuid4().hex[:8]
    return [f"lentes de contato diarias {tag}", f"armacoes de acetato {tag}"]


def _add_records(
    conn: psycopg.Connection[Any], ws_id: uuid.UUID, run_id: uuid.UUID, titles: list[str]
) -> None:
    now = datetime.now(UTC)
    for idx, title in enumerate(titles):
        doc = db.upsert_document(
            conn,
            workspace_id=ws_id,
            url=f"https://deep.test/{title.replace(' ', '-')}",
            canonical_url=f"https://deep.test/{title.replace(' ', '-')}",
            title=title,
            date_status="verified",
            published_at=now - timedelta(hours=idx + 1),
            fetch_status="ok",
            extracted_text=f"Detailed content {title}",
        )
        db.upsert_research_record(
            conn,
            workspace_id=ws_id,
            run_id=run_id,
            document_id=doc["id"],
            status="extracted",
            schema_version=1,
            payload={"headline": title, "summary": f"Summary {title}"},
        )


def _deep_run(
    conn: psycopg.Connection[Any],
    titles: list[str],
    *,
    run_cap_usd: Decimal = Decimal("50.00"),
    ids: tuple[uuid.UUID, uuid.UUID, uuid.UUID] | None = None,
) -> tuple[uuid.UUID, uuid.UUID, dict[str, Any], tuple[uuid.UUID, uuid.UUID, uuid.UUID]]:
    ws_id, user_id, camp_id = ids or _seed_workspace_campaign_owner(
        conn, config={"candidate_themes_count": 5, "research_depth": "deep"}
    )
    run_id = _make_run(
        conn, workspace_id=ws_id, campaign_id=camp_id, user_id=user_id, run_cap_usd=run_cap_usd
    )
    _add_records(conn, ws_id, run_id, titles)
    run_row = db.get_run(conn, workspace_id=ws_id, run_id=run_id)
    assert run_row is not None
    return ws_id, run_id, run_row, (ws_id, user_id, camp_id)


def test_deep_prescore_is_ledgered_and_cached(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    http = _Http(monkeypatch)
    titles = _titles()
    ws_id, run_id, run_row, ids = _deep_run(db_conn, titles)

    score.score_run(
        db_conn, run_row, llm_adapter=FakeLLM(), keyword_provider=DataForSEOKeywordProvider()
    )

    rows = _ledger(db_conn, ws_id)
    assert http.calls == 2
    assert [r["cost_usd"] for r in rows] == [TASK_PRICE, TASK_PRICE]
    assert {r["run_id"] for r in rows} == {run_id}

    db.update_run_status(
        db_conn, workspace_id=ws_id, run_id=run_id, expected_status=None, new_status="completed"
    )
    _ws, _run2, run_row2, _ids = _deep_run(db_conn, titles, ids=ids)
    score.score_run(
        db_conn, run_row2, llm_adapter=FakeLLM(), keyword_provider=DataForSEOKeywordProvider()
    )

    assert http.calls == 2
    assert len(_ledger(db_conn, ws_id)) == 2


def test_deep_prescore_stops_at_the_run_cap(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    http = _Http(monkeypatch)
    ws_id, run_id, run_row, _ids = _deep_run(
        db_conn,
        _titles(),
        run_cap_usd=Decimal("0.10"),
    )

    score.score_run(
        db_conn, run_row, llm_adapter=FakeLLM(), keyword_provider=DataForSEOKeywordProvider()
    )

    run_after = db.get_run(db_conn, workspace_id=ws_id, run_id=run_id)
    assert run_after is not None
    assert http.calls == 1
    assert len(_ledger(db_conn, ws_id)) == 1
    assert run_after["status"] == "blocked"


class _EstimateProvider:
    def healthcheck(self) -> None:
        return None

    def lookup(
        self, terms: list[str], locale: str, market: str, **kwargs: Any
    ) -> list[KeywordData]:
        return [KeywordData(keyword=terms[0], search_volume=1500, is_estimate=True)]


def test_estimated_volume_keeps_the_trend_score_flagged(db_conn: psycopg.Connection[Any]) -> None:
    ws_id, _run_id, run_row, _ids = _deep_run(db_conn, _titles()[:1])

    opps = score.score_run(
        db_conn, run_row, llm_adapter=FakeLLM(), keyword_provider=_EstimateProvider()
    )

    assert ws_id == run_row["workspace_id"]
    assert opps[0]["scores"]["trend"]["is_estimate"] is True


# --- Defect 3: the cache is keyed by the provider that answered -------------------------------


def _mock_autocomplete(monkeypatch: pytest.MonkeyPatch, phrases: list[str]) -> None:
    def fake_request(_method: str, _url: str, **_kwargs: Any) -> SafeResponse:
        body = json.dumps(["q", phrases]).encode("utf-8")
        return SafeResponse(status_code=200, headers={}, content=body)

    monkeypatch.setattr("engine.integrations.autocomplete_keywords.safe_request", fake_request)


def _cache_providers(conn: psycopg.Connection[Any], term: str) -> set[str]:
    rows = conn.execute(
        "SELECT provider FROM keyword_cache WHERE keyword_norm = %s", (term,)
    ).fetchall()
    return {str(r[0]) for r in rows}


def _brief_with_provider(conn: psycopg.Connection[Any], term: str, plugin: str) -> dict[str, Any]:
    env = _setup_approved_opportunity_env(
        conn,
        "kw-key",
        record_payload={"headline": term, "summary": "Teste", "seed_terms": [term]},
    )
    for port, name in (("llm", "fake"), ("keyword_provider", plugin)):
        set_workspace_integration(
            conn,
            workspace_id=env["workspace_id"],
            port=port,
            plugin=name,
            updated_by=env["user_id"],
        )
    return services.generate_brief(
        conn,
        workspace_id=env["workspace_id"],
        opportunity_id=env["opportunity"]["id"],
        user_id=env["user_id"],
        offline=False,
    )


def test_brief_caches_autocomplete_under_autocomplete(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    term = f"lentes multifocais {uuid.uuid4().hex[:6]}"
    _mock_autocomplete(monkeypatch, [f"{term} online", f"{term} preco"])

    _brief_with_provider(db_conn, term, "autocomplete")

    assert _cache_providers(db_conn, term) == {"autocomplete"}


def test_brief_caches_dataforseo_under_dataforseo(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    term = f"oculos de sol {uuid.uuid4().hex[:6]}"
    _Http(monkeypatch)

    _brief_with_provider(db_conn, term, "dataforseo")

    assert _cache_providers(db_conn, term) == {"dataforseo"}


# --- Defect 4: autocomplete returns its phrases -----------------------------------------------


def test_autocomplete_returns_the_suggested_phrases(monkeypatch: pytest.MonkeyPatch) -> None:
    phrases = ["comprar lentes online", "comprar lentes de contato"]
    _mock_autocomplete(monkeypatch, phrases)

    (row,) = AutocompleteKeywordProvider().lookup(["comprar lentes"], "pt-BR", "br")

    assert row.model_dump().get("related_queries") == phrases
    assert row.is_estimate is True


def test_phrases_survive_the_cache_and_reach_the_brief(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    term = f"lentes progressivas {uuid.uuid4().hex[:6]}"
    phrases = [f"{term} preco", f"{term} onde comprar"]
    _mock_autocomplete(monkeypatch, phrases)

    first = keywords_for(
        [term],
        conn=db_conn,
        locale="pt-BR",
        market="br",
        provider=AutocompleteKeywordProvider(),
        provider_name="autocomplete",
    )
    _mock_autocomplete(monkeypatch, [])
    cached = keywords_for(
        [term],
        conn=db_conn,
        locale="pt-BR",
        market="br",
        provider=AutocompleteKeywordProvider(),
        provider_name="autocomplete",
    )
    brief_row = _brief_with_provider(db_conn, term, "autocomplete")

    assert first[0].model_dump().get("related_queries") == phrases
    assert cached[0].model_dump().get("related_queries") == phrases
    assert brief_row["keywords"][0].get("related_queries") == phrases
    assert "related_queries" in get_brief_prompt_and_version()[0]
