"""`chain` keyword provider and per-term `source` (ADR-049, #195)."""

from __future__ import annotations

import base64
import json
import uuid
from decimal import Decimal
from typing import Any
from urllib.parse import parse_qs, urlparse

import psycopg
import pytest
from cryptography.fernet import Fernet
from pydantic import SecretStr, ValidationError

from engine import budget, db, services
from engine.contracts import KeywordData
from engine.integrations.autocomplete_keywords import AutocompleteKeywordProvider
from engine.integrations.config import plugin_config, set_workspace_integration
from engine.integrations.dataforseo import DataForSEOKeywordProvider
from engine.integrations.gsc_keywords import GSCKeywordProvider
from engine.integrations.keyword_chain import ChainKeywordProvider
from engine.integrations.registry import IntegrationMisconfigured, UnsupportedLocale
from engine.safe_http import SafeResponse
from engine.seo import keywords_for, provider_name_for
from engine.strategy import score
from tests.test_brief import _setup_approved_opportunity_env
from tests.test_gsc_keywords import GSC_SETTINGS, FakeSearchConsole, row, seed_workspace
from tests.test_keyword_defects import _brief_with_seeds, _cache_providers, _ledger
from tests.test_m12_01_theme_pool_discovery import _seed_workspace_campaign_owner
from tests.test_seo import _seed_test_run, _seed_test_workspace_and_campaign

TASK_PRICE = Decimal("0.09")
CREDS = {"dataforseo_login": "chain-login", "dataforseo_password": "chain-pass"}


@pytest.fixture(autouse=True)
def _encryption_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APP_ENCRYPTION_KEY", Fernet.generate_key().decode())


class FakeAutocomplete:
    """Answers each autocomplete request from a table of phrases per term; 500 when `down`."""

    def __init__(
        self,
        monkeypatch: pytest.MonkeyPatch,
        phrases_by_term: dict[str, list[str]] | None = None,
        *,
        down: bool = False,
    ) -> None:
        self.phrases_by_term = phrases_by_term or {}
        self.down = down
        self.terms: list[str] = []
        monkeypatch.setattr("engine.integrations.autocomplete_keywords.safe_request", self._request)

    def _request(self, _method: str, url: str, **_kwargs: Any) -> SafeResponse:
        term = parse_qs(urlparse(url).query)["q"][0]
        self.terms.append(term)
        if self.down:
            return SafeResponse(status_code=500, headers={}, content=b"")
        body = json.dumps(["q", self.phrases_by_term.get(term, [])]).encode()
        return SafeResponse(status_code=200, headers={}, content=body)


class FakeDataForSEO:
    """Answers each DataForSEO task with 500 searches per term; records auth and terms."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self.auth: list[str] = []
        self.terms: list[list[str]] = []
        monkeypatch.setattr("engine.integrations.dataforseo.safe_request", self._request)

    def _request(self, _method: str, _url: str, **kwargs: Any) -> SafeResponse:
        self.auth.append(kwargs["headers"]["Authorization"])
        terms = kwargs["json_data"][0]["keywords"]
        self.terms.append(terms)
        rows = [{"keyword": t, "search_volume": 500, "cpc": 0.4} for t in terms]
        body = json.dumps({"tasks": [{"result": rows}]}).encode()
        return SafeResponse(status_code=200, headers={}, content=body)


def _workspace_with_a_run_cap_of_5_cents(
    conn: psycopg.Connection[Any],
) -> tuple[uuid.UUID, uuid.UUID]:
    ws_id, camp_id, _user = _seed_test_workspace_and_campaign(conn)
    run_id = _seed_test_run(conn, workspace_id=ws_id, campaign_id=camp_id)
    conn.execute("UPDATE runs SET run_cap_usd = 0.05 WHERE id = %s", (run_id,))
    conn.commit()
    return ws_id, run_id


def _chain(**settings: Any) -> ChainKeywordProvider:
    return ChainKeywordProvider(ChainKeywordProvider.Settings(**settings))


def _lookup(
    chain: ChainKeywordProvider,
    conn: psycopg.Connection[Any],
    ws_id: uuid.UUID,
    terms: list[str],
    **extra: Any,
) -> list[KeywordData]:
    return chain.lookup(terms, "pt-BR", "br", conn=conn, workspace_id=ws_id, **extra)


# --- Settings ---------------------------------------------------------------------------------


def test_chain_settings_hold_a_checked_provider_list() -> None:
    assert _chain().settings.providers == ["gsc", "autocomplete", "dataforseo"]
    assert _chain(providers=["autocomplete", "gsc"]).settings.providers == ["autocomplete", "gsc"]
    for bad in (["chain"], ["gsc", "bing"], ["gsc", "gsc"], []):
        with pytest.raises(ValidationError):
            ChainKeywordProvider.Settings(providers=bad)


def test_chain_providers_are_a_list_setting_that_round_trips_through_save_integration(
    db_conn: psycopg.Connection[Any],
) -> None:
    specs = {
        f["name"]: f for f in services.extract_settings_field_specs(ChainKeywordProvider.Settings)
    }
    ws_id, user_id, _camp = _seed_workspace_campaign_owner(db_conn)
    services.save_integration(
        db_conn,
        workspace_id=ws_id,
        user_id=user_id,
        port="keyword_provider",
        plugin="chain",
        settings={"providers": ["autocomplete", "gsc"]},
        encryption_key=Fernet.generate_key().decode(),
    )
    stored = db.get_workspace_integration(db_conn, workspace_id=ws_id, port="keyword_provider")

    assert (specs["providers"]["widget"], specs["providers"]["field_type"]) == ("list", "array")
    assert specs["providers"]["default"] == ["gsc", "autocomplete", "dataforseo"]
    assert (specs["dataforseo_login"]["widget"], specs["dataforseo_password"]["widget"]) == (
        "text",
        "password",
    )
    assert stored is not None
    assert stored["settings"]["providers"] == ["autocomplete", "gsc"]


# --- Order of the steps -----------------------------------------------------------------------


def test_chain_term_without_gsc_data_falls_through_to_autocomplete(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    ws_id = seed_workspace(db_conn)
    FakeSearchConsole(monkeypatch, {"lentes de contato": [row("lentes de contato", 120)]})
    auto = FakeAutocomplete(monkeypatch, {"oculos de grau": ["oculos de grau online"]})

    have, lack = _lookup(_chain(), db_conn, ws_id, ["lentes de contato", "oculos de grau"])

    assert (have.search_volume, have.is_estimate, have.source) == (120, False, "gsc")
    assert (lack.is_estimate, lack.related_queries, lack.source) == (
        True,
        ["oculos de grau online"],
        "autocomplete",
    )
    assert auto.terms == ["oculos de grau"]


def test_chain_stops_at_gsc_when_every_term_has_data(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    ws_id = seed_workspace(db_conn)
    FakeSearchConsole(monkeypatch, {"lentes": [row("lentes", 10)], "oculos": [row("oculos", 20)]})
    auto = FakeAutocomplete(monkeypatch)
    dfs = FakeDataForSEO(monkeypatch)

    rows = _lookup(_chain(**CREDS), db_conn, ws_id, ["lentes", "oculos"])

    assert [(r.search_volume, r.source) for r in rows] == [(10, "gsc"), (20, "gsc")]
    assert (auto.terms, dfs.terms) == ([], [])


def test_chain_follows_the_configured_order(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    ws_id = seed_workspace(db_conn)
    FakeSearchConsole(monkeypatch, {"lentes": [row("lentes", 10)]})
    FakeAutocomplete(monkeypatch, {"lentes": ["lentes online"]})

    (kw,) = _lookup(_chain(providers=["autocomplete", "gsc"]), db_conn, ws_id, ["lentes"])

    assert kw.source == "autocomplete"


# --- The DataForSEO step ----------------------------------------------------------------------


@pytest.mark.parametrize(
    "creds",
    [{}, {"dataforseo_login": "chain-login"}, {"dataforseo_password": "chain-pass"}],
)
def test_chain_skips_dataforseo_without_both_credentials(
    db_conn: psycopg.Connection[Any],
    monkeypatch: pytest.MonkeyPatch,
    creds: dict[str, str],
) -> None:
    monkeypatch.setenv("DATAFORSEO_LOGIN", "env-login")
    monkeypatch.setenv("DATAFORSEO_PASSWORD", "env-pass")
    ws_id = seed_workspace(db_conn)
    FakeSearchConsole(monkeypatch)
    FakeAutocomplete(monkeypatch)
    dfs = FakeDataForSEO(monkeypatch)

    (kw,) = _lookup(_chain(**creds), db_conn, ws_id, ["lentes"])

    assert dfs.terms == []
    assert _ledger(db_conn, ws_id) == []
    assert (kw.search_volume, kw.is_estimate, kw.source, kw.cacheable) == (
        0,
        True,
        "autocomplete",
        True,
    )


def test_chain_uses_dataforseo_with_its_own_credentials_and_ledgers_the_task(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("DATAFORSEO_LOGIN", "env-login")
    monkeypatch.setenv("DATAFORSEO_PASSWORD", "env-pass")
    ws_id = seed_workspace(db_conn)
    FakeSearchConsole(monkeypatch, {"lentes": [row("lentes", 10)]})
    FakeAutocomplete(monkeypatch)
    dfs = FakeDataForSEO(monkeypatch)

    have, lack = _lookup(_chain(**CREDS), db_conn, ws_id, ["lentes", "armacao rara"])

    assert (have.source, lack.source) == ("gsc", "dataforseo")
    assert (lack.search_volume, lack.is_estimate) == (500, False)
    assert dfs.terms == [["armacao rara"]]
    assert dfs.auth == ["Basic " + base64.b64encode(b"chain-login:chain-pass").decode("ascii")]
    assert [(r["units"], r["cost_usd"]) for r in _ledger(db_conn, ws_id)] == [
        (Decimal("1"), TASK_PRICE)
    ]


def test_chain_dataforseo_step_still_stops_at_the_run_cap(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    ws_id, run_id = _workspace_with_a_run_cap_of_5_cents(db_conn)
    FakeSearchConsole(monkeypatch)
    FakeAutocomplete(monkeypatch)
    dfs = FakeDataForSEO(monkeypatch)

    with pytest.raises(budget.BudgetCapReached):
        _lookup(_chain(**CREDS), db_conn, ws_id, ["lentes"], run_id=run_id)

    assert dfs.terms == []
    assert _ledger(db_conn, ws_id) == []


# --- Failures ---------------------------------------------------------------------------------


def test_chain_step_error_sends_its_terms_to_the_next_step(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    ws_id = seed_workspace(db_conn)
    FakeSearchConsole(monkeypatch)
    FakeAutocomplete(monkeypatch, down=True)
    FakeDataForSEO(monkeypatch)

    (kw,) = _lookup(_chain(**CREDS), db_conn, ws_id, ["lentes"])

    assert (kw.search_volume, kw.source) == (500, "dataforseo")


def test_chain_open_rows_are_not_cached_when_a_later_step_failed(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    term = f"lentes abertas {uuid.uuid4().hex[:6]}"
    ws_id = seed_workspace(db_conn)
    FakeSearchConsole(monkeypatch)
    FakeAutocomplete(monkeypatch, down=True)
    chain = _chain(providers=["gsc", "autocomplete"])

    (kw,) = _lookup(chain, db_conn, ws_id, [term])
    _cached(db_conn, chain, ws_id, term)

    assert (kw.search_volume, kw.is_estimate, kw.cacheable) == (0, True, False)
    assert _cache_providers(db_conn, term) == set()


def test_chain_answer_after_a_failed_step_is_not_cached(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    term = f"lentes depois {uuid.uuid4().hex[:6]}"
    ws_id = seed_workspace(db_conn)
    FakeSearchConsole(monkeypatch, query_status=503)
    FakeAutocomplete(monkeypatch, {term: ["lentes de contato", "lentes coloridas"]})
    chain = _chain(providers=["gsc", "autocomplete"])

    (kw,) = _lookup(chain, db_conn, ws_id, [term])
    _cached(db_conn, chain, ws_id, term)

    assert (kw.source, kw.cacheable) == ("autocomplete", False)
    assert _cache_providers(db_conn, term) == set()


@pytest.mark.parametrize("access", ["no_gsc_integration", "route_monitors_off"])
def test_chain_without_search_console_access_still_caches_the_later_answer(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch, access: str
) -> None:
    term = f"lentes sem gsc {uuid.uuid4().hex[:6]}"
    ws_id = seed_workspace(db_conn, with_gsc=access == "route_monitors_off")
    if access == "route_monitors_off":
        db.set_workspace_config_key(
            db_conn,
            workspace_id=ws_id,
            key="enabled_capabilities",
            value=["core-compliance"],
        )
    FakeSearchConsole(monkeypatch)
    FakeAutocomplete(monkeypatch, {term: ["lentes de contato"]})
    chain = _chain(providers=["gsc", "autocomplete"])

    (kw,) = _lookup(chain, db_conn, ws_id, [term])
    _cached(db_conn, chain, ws_id, term)

    assert (kw.source, kw.cacheable) == ("autocomplete", True)
    assert len(_cache_providers(db_conn, term)) == 1


def test_chain_logs_a_failed_step_without_its_message(
    db_conn: psycopg.Connection[Any],
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    ws_id = seed_workspace(db_conn)
    FakeSearchConsole(monkeypatch)
    FakeAutocomplete(monkeypatch, down=True)

    with caplog.at_level("WARNING", logger="engine.integrations.keyword_chain"):
        _lookup(_chain(providers=["gsc", "autocomplete"]), db_conn, ws_id, ["lentes"])

    assert [r.getMessage() for r in caplog.records] == [
        "keyword chain step autocomplete failed (ValueError); trying the next step"
    ]


def test_chain_logs_a_failing_search_console_step(
    db_conn: psycopg.Connection[Any],
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    ws_id = seed_workspace(db_conn)
    FakeSearchConsole(monkeypatch, query_status=403)
    FakeAutocomplete(monkeypatch, {"lentes": ["lentes online"]})

    with caplog.at_level("WARNING"):
        _lookup(_chain(providers=["gsc", "autocomplete"]), db_conn, ws_id, ["lentes"])

    assert [r.getMessage() for r in caplog.records] == [
        "keyword step gsc failed (GSCQueryError); no data for its terms"
    ]


def test_chain_raises_a_misconfigured_step(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    ws_id = seed_workspace(db_conn)
    FakeSearchConsole(monkeypatch)

    def refuse(*_args: Any, **_kwargs: Any) -> list[KeywordData]:
        raise IntegrationMisconfigured("refused endpoint")

    monkeypatch.setattr(AutocompleteKeywordProvider, "lookup", refuse)

    with pytest.raises(IntegrationMisconfigured):
        _lookup(_chain(providers=["gsc", "autocomplete"]), db_conn, ws_id, ["lentes"])


def test_chain_raises_an_unsupported_locale(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    ws_id = seed_workspace(db_conn)
    FakeSearchConsole(monkeypatch)
    FakeAutocomplete(monkeypatch)

    with pytest.raises(UnsupportedLocale):
        ChainKeywordProvider().lookup(["lentes"], "fr-FR", "fr", conn=db_conn, workspace_id=ws_id)


def test_chain_with_route_monitors_off_falls_through_to_autocomplete(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    ws_id = seed_workspace(db_conn)
    gsc = FakeSearchConsole(monkeypatch, {"lentes": [row("lentes", 10)]})
    FakeAutocomplete(monkeypatch, {"lentes": ["lentes online"]})
    db.set_workspace_config_key(
        db_conn,
        workspace_id=ws_id,
        key="enabled_capabilities",
        value=["core-compliance"],
    )

    (kw,) = _lookup(_chain(), db_conn, ws_id, ["lentes"])

    assert gsc.bodies == []
    assert kw.source == "autocomplete"


def test_chain_cache_key_follows_the_dataforseo_step_being_on_or_off(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    term = f"lentes chave {uuid.uuid4().hex[:6]}"
    ws_id = seed_workspace(db_conn)
    FakeSearchConsole(monkeypatch)
    FakeAutocomplete(monkeypatch, {term: [f"{term} online"]})

    _cached(db_conn, _chain(), ws_id, term)
    _cached(db_conn, _chain(**CREDS), ws_id, term)
    _cached(db_conn, _chain(dataforseo_login="chain-login"), ws_id, term)

    assert len(_cache_providers(db_conn, term)) == 2


def test_offline_brief_keywords_carry_a_source(db_conn: psycopg.Connection[Any]) -> None:
    env = _setup_approved_opportunity_env(
        db_conn,
        "kw-offline",
        record_payload={"headline": f"lentes offline {uuid.uuid4().hex[:6]}", "summary": "Teste"},
    )

    brief = services.generate_brief(
        db_conn,
        workspace_id=env["workspace_id"],
        opportunity_id=env["opportunity"]["id"],
        user_id=env["user_id"],
        offline=True,
    )

    assert brief["keywords"] != []
    assert {k["source"] for k in brief["keywords"]} == {"fake"}


def test_chain_without_any_working_step_returns_an_uncached_estimate(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    ws_id = seed_workspace(db_conn)
    FakeAutocomplete(monkeypatch, down=True)

    (kw,) = _lookup(_chain(providers=["autocomplete"]), db_conn, ws_id, ["lentes"])

    assert (kw.keyword, kw.search_volume, kw.is_estimate, kw.cacheable) == (
        "lentes",
        0,
        True,
        False,
    )


def test_chain_reads_its_dataforseo_secret_from_the_saved_integration(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    key = Fernet.generate_key().decode()
    ws_id, user_id, _camp = _seed_workspace_campaign_owner(db_conn)
    services.save_integration(
        db_conn,
        workspace_id=ws_id,
        user_id=user_id,
        port="keyword_provider",
        plugin="chain",
        settings={"providers": ["dataforseo"], "dataforseo_login": "chain-login"},
        secrets={"dataforseo_password": "chain-pass"},
        encryption_key=key,
    )
    stored = db.get_workspace_integration(db_conn, workspace_id=ws_id, port="keyword_provider")
    dfs = FakeDataForSEO(monkeypatch)

    cls, cfg = plugin_config(
        db_conn, workspace_id=ws_id, port="keyword_provider", encryption_key=key
    )
    (kw,) = _lookup(cls(settings=cfg), db_conn, ws_id, ["lentes"])

    assert stored is not None
    assert "dataforseo_password" not in stored["settings"]
    assert (kw.source, kw.search_volume) == ("dataforseo", 500)
    assert dfs.auth == ["Basic " + base64.b64encode(b"chain-login:chain-pass").decode("ascii")]


# --- `source` on the single-source plugins, through the cache, to the brief and the scorer ----


def test_autocomplete_and_dataforseo_rows_carry_their_source(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    FakeAutocomplete(monkeypatch, {"lentes": ["lentes online"]})
    FakeDataForSEO(monkeypatch)
    dfs_provider = DataForSEOKeywordProvider(
        DataForSEOKeywordProvider.Settings(api_login="login", api_password=SecretStr("pass"))
    )

    (auto,) = AutocompleteKeywordProvider().lookup(["lentes"], "pt-BR", "br")
    (dfs,) = dfs_provider.lookup(["lentes"], "pt-BR", "br")

    assert (auto.source, dfs.source) == ("autocomplete", "dataforseo")


def test_source_survives_the_keyword_cache(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    term = f"lentes multifocais {uuid.uuid4().hex[:6]}"
    auto = FakeAutocomplete(monkeypatch, {term: [f"{term} online"]})
    provider = AutocompleteKeywordProvider()

    first = keywords_for([term], conn=db_conn, provider=provider)
    second = keywords_for([term], conn=db_conn, provider=provider)

    assert [first[0].source, second[0].source] == ["autocomplete", "autocomplete"]
    assert auto.terms == [term]


def test_brief_stores_the_source_of_each_keyword(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    term = f"lentes diarias {uuid.uuid4().hex[:6]}"
    FakeAutocomplete(monkeypatch, {term: [f"{term} online"]})

    brief = _brief_with_seeds(db_conn, [term], "autocomplete")

    assert [k["source"] for k in brief["keywords"]] == ["autocomplete"]


def test_brief_for_idea_returns_the_keyword_sources(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    term = f"lentes anuais {uuid.uuid4().hex[:6]}"
    FakeAutocomplete(monkeypatch, {term: [f"{term} online"]})
    env = _setup_approved_opportunity_env(
        db_conn, "kw-api", record_payload={"headline": term, "summary": "Teste"}
    )
    for port, plugin in (("llm", "fake"), ("keyword_provider", "autocomplete")):
        set_workspace_integration(
            db_conn,
            workspace_id=env["workspace_id"],
            port=port,
            plugin=plugin,
            updated_by=env["user_id"],
        )
    services.generate_brief(
        db_conn,
        workspace_id=env["workspace_id"],
        opportunity_id=env["opportunity"]["id"],
        user_id=env["user_id"],
        offline=False,
    )

    data = services.get_brief_for_idea(
        db_conn,
        workspace_id=env["workspace_id"],
        opportunity_id=env["opportunity"]["id"],
        user_id=env["user_id"],
    )

    sources = {k["keyword"]: k["source"] for k in data["brief"]["keywords"]}
    assert sources[term] == "autocomplete"


def test_prescore_lookup_returns_the_source(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    ws_id, camp_id, _user = _seed_test_workspace_and_campaign(db_conn)
    run_id = _seed_test_run(db_conn, workspace_id=ws_id, campaign_id=camp_id)
    term = f"lentes mensais {uuid.uuid4().hex[:6]}"
    FakeAutocomplete(monkeypatch, {term: [f"{term} online"]})

    hit = score._lookup_prescore_keyword_data(
        db_conn,
        {"payload": {"headline": term}},
        keyword_provider=AutocompleteKeywordProvider(),
        workspace_id=ws_id,
        run_id=run_id,
        locale="pt-BR",
        market="br",
    )

    assert hit is not None
    assert hit.source == "autocomplete"


# --- The cache never carries one workspace's Search Console data to another -------------------


def _cached(conn: psycopg.Connection[Any], provider: Any, ws_id: uuid.UUID, term: str) -> Any:
    return keywords_for(
        [term],
        conn=conn,
        workspace_id=ws_id,
        provider=provider,
        provider_name=provider_name_for(provider),
    )[0]


@pytest.mark.parametrize("plugin", ["gsc", "chain"])
def test_workspace_b_never_gets_workspace_a_search_console_rows(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch, plugin: str
) -> None:
    term = f"lentes privadas {uuid.uuid4().hex[:6]}"
    provider = (
        GSCKeywordProvider() if plugin == "gsc" else _chain(providers=["gsc", "autocomplete"])
    )
    FakeAutocomplete(monkeypatch)
    ws_a, ws_b = seed_workspace(db_conn), seed_workspace(db_conn)

    FakeSearchConsole(monkeypatch, {term: [row(term, 240)]})
    a = _cached(db_conn, provider, ws_a, term)
    FakeSearchConsole(monkeypatch)
    b = _cached(db_conn, provider, ws_b, term)

    assert (a.search_volume, a.source) == (240, "gsc")
    assert (b.search_volume, b.is_estimate) == (0, True)
    keys = _cache_providers(db_conn, term)
    assert keys != set()
    assert all(k.startswith(f"{plugin}@") for k in keys)


def test_workspace_without_search_console_caches_nothing(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    term = f"lentes sem gsc {uuid.uuid4().hex[:6]}"
    FakeSearchConsole(monkeypatch)
    ws_id = seed_workspace(db_conn, with_gsc=False)

    kw = _cached(db_conn, GSCKeywordProvider(), ws_id, term)

    assert (kw.search_volume, kw.is_estimate) == (0, True)
    assert _cache_providers(db_conn, term) == set()


@pytest.mark.parametrize("plugin", ["gsc", "chain"])
def test_search_console_provider_without_a_workspace_skips_the_shared_cache(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch, plugin: str
) -> None:
    term = f"lentes sem workspace {uuid.uuid4().hex[:6]}"
    provider = GSCKeywordProvider() if plugin == "gsc" else _chain(providers=["gsc"])
    db.upsert_keyword_cache(
        db_conn,
        provider=plugin,
        locale="pt-BR",
        market="br",
        keywords_data=[
            {
                "keyword_norm": term,
                "data": KeywordData(keyword=term, search_volume=999, source="gsc").model_dump(),
            }
        ],
    )
    FakeSearchConsole(monkeypatch)

    (kw,) = keywords_for(
        [term],
        conn=db_conn,
        provider=provider,
        provider_name=provider_name_for(provider),
    )

    assert (kw.search_volume, kw.is_estimate) == (0, True)
    assert _cache_providers(db_conn, term) == {plugin}


def test_brief_with_the_chain_stores_the_source_per_term(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    tag = uuid.uuid4().hex[:6]
    with_data, without = f"lentes {tag}", f"armacoes {tag}"
    FakeSearchConsole(monkeypatch, {with_data: [row(with_data, 77)]})
    FakeAutocomplete(monkeypatch, {without: [f"{without} online"]})
    env = _setup_approved_opportunity_env(
        db_conn,
        "kw-chain",
        record_payload={
            "headline": with_data,
            "summary": "Teste",
            "seed_terms": [with_data, without],
        },
    )
    for port, plugin, settings in (
        ("llm", "fake", None),
        ("analytics_source", "gsc", GSC_SETTINGS),
        ("keyword_provider", "chain", {"providers": ["gsc", "autocomplete"]}),
    ):
        set_workspace_integration(
            db_conn,
            workspace_id=env["workspace_id"],
            port=port,
            plugin=plugin,
            settings=settings,
            updated_by=env["user_id"],
        )

    brief = services.generate_brief(
        db_conn,
        workspace_id=env["workspace_id"],
        opportunity_id=env["opportunity"]["id"],
        user_id=env["user_id"],
        offline=False,
    )

    by_kw = {k["keyword"]: k for k in brief["keywords"]}
    assert (by_kw[with_data]["search_volume"], by_kw[with_data]["source"]) == (77, "gsc")
    assert by_kw[without]["source"] == "autocomplete"
    keys = _cache_providers(db_conn, with_data)
    assert keys != set()
    assert all(k.startswith("chain@") for k in keys)
