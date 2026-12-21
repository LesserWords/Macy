"""`gsc` keyword provider: Search Console impressions as the demand signal (ADR-049, #195)."""

from __future__ import annotations

import json
import uuid
from datetime import date, timedelta
from typing import Any

import psycopg
import pytest

from engine import db
from engine.integrations.config import set_workspace_integration
from engine.integrations.gsc_keywords import GSCKeywordProvider
from engine.integrations.registry import UnsupportedLocale
from engine.safe_http import SafeResponse
from tests.test_seo import _seed_test_workspace_and_campaign

SITE = "https://loja.example/"
GSC_SETTINGS = {
    "site_url": SITE,
    "auth_mode": "oauth2",
    "client_id": "cid",
    "client_secret": "csecret",
    "refresh_token": "rtoken",
}


def row(query: str, impressions: int) -> dict[str, Any]:
    """One Search Analytics row for the `query` dimension."""
    return {"keys": [query], "clicks": 1, "impressions": impressions, "ctr": 0.01, "position": 7.0}


class FakeSearchConsole:
    """Answers the token call and each Search Analytics call from a table of rows per term."""

    def __init__(
        self,
        monkeypatch: pytest.MonkeyPatch,
        rows_by_term: dict[str, list[dict[str, Any]]] | None = None,
        token_status: int = 200,
        query_status: int = 200,
    ) -> None:
        self.rows_by_term = rows_by_term or {}
        self.token_status = token_status
        self.query_status = query_status
        self.bodies: list[dict[str, Any]] = []
        monkeypatch.setattr("engine.safe_http.safe_request", self._request)

    def _request(self, _method: str, url: str, **kwargs: Any) -> SafeResponse:
        if "oauth2.googleapis.com/token" in url:
            body = json.dumps({"access_token": "tok"} if self.token_status == 200 else {})
            return SafeResponse(status_code=self.token_status, headers={}, content=body.encode())
        body_in = kwargs["json_data"]
        self.bodies.append(body_in)
        filters = body_in["dimensionFilterGroups"][0]["filters"]
        term = next(f["expression"] for f in filters if f["dimension"] == "query")
        payload = {"rows": self.rows_by_term.get(term, [])}
        return SafeResponse(
            status_code=self.query_status, headers={}, content=json.dumps(payload).encode()
        )


def seed_workspace(conn: psycopg.Connection[Any], *, with_gsc: bool = True) -> uuid.UUID:
    """A workspace; with its `analytics_source` set to `gsc` unless `with_gsc` is false."""
    ws_id, _camp, user_id = _seed_test_workspace_and_campaign(conn)
    if with_gsc:
        set_workspace_integration(
            conn,
            workspace_id=ws_id,
            port="analytics_source",
            plugin="gsc",
            settings=GSC_SETTINGS,
            updated_by=user_id,
        )
    return ws_id


def test_gsc_row_sums_the_impressions_of_the_matching_queries(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    ws_id = seed_workspace(db_conn)
    FakeSearchConsole(
        monkeypatch,
        {
            "lentes de contato": [
                row("lentes de contato diarias", 80),
                row("lentes de contato", 120),
                row("lentes de contato coloridas", 40),
            ]
        },
    )

    (kw,) = GSCKeywordProvider().lookup(
        ["lentes de contato"], "pt-BR", "br", conn=db_conn, workspace_id=ws_id
    )

    assert kw.search_volume == 240
    assert kw.is_estimate is False
    assert (kw.difficulty, kw.cpc_usd, kw.intent, kw.source) == (0.0, 0.0, "informational", "gsc")
    assert kw.related_queries == [
        "lentes de contato",
        "lentes de contato diarias",
        "lentes de contato coloridas",
    ]


def test_gsc_request_filters_by_query_and_country_over_28_days(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    ws_id = seed_workspace(db_conn)
    gsc = FakeSearchConsole(monkeypatch, {"lentes": [row("lentes", 5)]})

    GSCKeywordProvider().lookup(["lentes"], "pt-BR", "br", conn=db_conn, workspace_id=ws_id)

    today = date.today()
    assert gsc.bodies == [
        {
            "startDate": (today - timedelta(days=27)).isoformat(),
            "endDate": today.isoformat(),
            "dimensions": ["query"],
            "rowLimit": 25,
            "dimensionFilterGroups": [
                {
                    "filters": [
                        {"dimension": "query", "operator": "contains", "expression": "lentes"},
                        {"dimension": "country", "operator": "equals", "expression": "bra"},
                    ]
                }
            ],
        }
    ]


def test_gsc_country_follows_the_market(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    ws_id = seed_workspace(db_conn)
    gsc = FakeSearchConsole(monkeypatch, {"contact lenses": [row("contact lenses", 9)]})

    GSCKeywordProvider().lookup(["contact lenses"], "en-US", "us", conn=db_conn, workspace_id=ws_id)

    countries = [b["dimensionFilterGroups"][0]["filters"][1] for b in gsc.bodies]
    assert countries == [{"dimension": "country", "operator": "equals", "expression": "usa"}]


def test_gsc_term_without_rows_is_an_estimate_with_no_volume(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    ws_id = seed_workspace(db_conn)
    FakeSearchConsole(monkeypatch, {"lentes": [row("lentes", 30)]})

    have, lack = GSCKeywordProvider().lookup(
        ["lentes", "armacao de titanio"], "pt-BR", "br", conn=db_conn, workspace_id=ws_id
    )

    assert (have.search_volume, have.is_estimate) == (30, False)
    assert (lack.search_volume, lack.is_estimate, lack.related_queries) == (0, True, [])


@pytest.mark.parametrize("with_conn", [True, False])
def test_gsc_without_an_analytics_source_has_no_data(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch, with_conn: bool
) -> None:
    ws_id = seed_workspace(db_conn, with_gsc=False)
    gsc = FakeSearchConsole(monkeypatch, {"lentes": [row("lentes", 30)]})

    (kw,) = GSCKeywordProvider().lookup(
        ["lentes"], "pt-BR", "br", conn=db_conn if with_conn else None, workspace_id=ws_id
    )

    assert gsc.bodies == []
    assert (kw.search_volume, kw.is_estimate, kw.cacheable) == (0, True, False)


def test_gsc_with_another_analytics_plugin_has_no_data(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    ws_id, _camp, user_id = _seed_test_workspace_and_campaign(db_conn)
    set_workspace_integration(
        db_conn, workspace_id=ws_id, port="analytics_source", plugin="fake", updated_by=user_id
    )
    gsc = FakeSearchConsole(monkeypatch, {"lentes": [row("lentes", 30)]})

    (kw,) = GSCKeywordProvider().lookup(["lentes"], "pt-BR", "br", conn=db_conn, workspace_id=ws_id)

    assert gsc.bodies == []
    assert (kw.search_volume, kw.is_estimate) == (0, True)


def test_gsc_auth_failure_has_no_data_and_is_not_cached(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    ws_id = seed_workspace(db_conn)
    gsc = FakeSearchConsole(monkeypatch, {"lentes": [row("lentes", 30)]}, token_status=401)

    (kw,) = GSCKeywordProvider().lookup(["lentes"], "pt-BR", "br", conn=db_conn, workspace_id=ws_id)

    assert gsc.bodies == []
    assert (kw.search_volume, kw.is_estimate, kw.cacheable) == (0, True, False)


def test_gsc_related_queries_are_clean_and_bounded(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    ws_id = seed_workspace(db_conn)
    rows = [row(f"lentes {i}", 100 - i) for i in range(12)]
    rows.append(row("lentes https://spam.example/x", 999))
    FakeSearchConsole(monkeypatch, {"lentes": rows})

    (kw,) = GSCKeywordProvider().lookup(["lentes"], "pt-BR", "br", conn=db_conn, workspace_id=ws_id)

    assert kw.related_queries == [f"lentes {i}" for i in range(10)]
    assert kw.search_volume == 2133


def test_gsc_intent_follows_the_matching_queries(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    ws_id = seed_workspace(db_conn)
    FakeSearchConsole(monkeypatch, {"lentes": [row("comprar lentes", 50)]})

    (kw,) = GSCKeywordProvider().lookup(["lentes"], "pt-BR", "br", conn=db_conn, workspace_id=ws_id)

    assert kw.intent == "transactional"


def test_gsc_unmapped_locale_is_refused(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    ws_id = seed_workspace(db_conn)
    FakeSearchConsole(monkeypatch)

    with pytest.raises(UnsupportedLocale):
        GSCKeywordProvider().lookup(["lentes"], "fr-FR", "fr", conn=db_conn, workspace_id=ws_id)
    with pytest.raises(UnsupportedLocale):
        GSCKeywordProvider().lookup(["lentes"], "pt-BR", "us", conn=db_conn, workspace_id=ws_id)


def test_gsc_window_is_exactly_28_days_including_today(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    ws_id = seed_workspace(db_conn)
    gsc = FakeSearchConsole(monkeypatch, {"lentes": [row("lentes", 5)]})

    GSCKeywordProvider().lookup(["lentes"], "pt-BR", "br", conn=db_conn, workspace_id=ws_id)

    spans = [
        (date.fromisoformat(b["endDate"]) - date.fromisoformat(b["startDate"])).days + 1
        for b in gsc.bodies
    ]
    assert spans == [28]


def test_gsc_row_without_credentials_has_no_data_and_is_not_cached(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    ws_id, _camp, user_id = _seed_test_workspace_and_campaign(db_conn)
    set_workspace_integration(
        db_conn,
        workspace_id=ws_id,
        port="analytics_source",
        plugin="gsc",
        settings={"site_url": SITE},
        updated_by=user_id,
    )
    gsc = FakeSearchConsole(monkeypatch, {"lentes": [row("lentes", 30)]})

    (kw,) = GSCKeywordProvider().lookup(["lentes"], "pt-BR", "br", conn=db_conn, workspace_id=ws_id)

    assert gsc.bodies == []
    assert (kw.search_volume, kw.is_estimate, kw.cacheable) == (0, True, False)


@pytest.mark.parametrize("status", [403, 429, 503])
def test_gsc_failed_query_has_no_data_and_is_not_cached(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch, status: int
) -> None:
    ws_id = seed_workspace(db_conn)
    FakeSearchConsole(monkeypatch, {"lentes": [row("lentes", 30)]}, query_status=status)

    (kw,) = GSCKeywordProvider().lookup(["lentes"], "pt-BR", "br", conn=db_conn, workspace_id=ws_id)

    assert (kw.search_volume, kw.is_estimate, kw.cacheable) == (0, True, False)


def test_gsc_with_route_monitors_off_has_no_data(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    ws_id = seed_workspace(db_conn)
    gsc = FakeSearchConsole(monkeypatch, {"lentes": [row("lentes", 30)]})
    db.update_workspace_config(
        db_conn, workspace_id=ws_id, config={"enabled_capabilities": ["core-compliance"]}
    )

    (kw,) = GSCKeywordProvider().lookup(["lentes"], "pt-BR", "br", conn=db_conn, workspace_id=ws_id)

    assert gsc.bodies == []
    assert (kw.search_volume, kw.is_estimate, kw.cacheable) == (0, True, False)
