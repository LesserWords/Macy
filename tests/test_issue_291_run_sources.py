"""Red tests for #291: a run reads the sources of the workspace's pack only."""

from __future__ import annotations

import logging
import uuid
from datetime import date, datetime
from typing import Any

import psycopg
import pytest

from engine import db, research, services
from engine.contracts import ResearchRecord
from tests.run_seed import seed_run


class _Spy:
    """Fake feed, search and extractor ports that record every request and find nothing."""

    def __init__(self) -> None:
        self.feeds: set[str] = set()
        self.queries: set[str] = set()

    def healthcheck(self) -> None:
        return None

    def fetch_feed(self, url: str, since: datetime | None = None) -> list[ResearchRecord]:
        self.feeds.add(url)
        return []

    def search(
        self, query: str, locale: str, market: str, since: date | None = None
    ) -> list[ResearchRecord]:
        self.queries.add(query)
        return []

    def extract(self, url: str, html: str | None = None) -> ResearchRecord:
        raise AssertionError(url)


def _add(  # noqa: PLR0913
    conn: psycopg.Connection[Any],
    pack: str,
    tag: str,
    mode: str,
    *,
    workspace_id: uuid.UUID | None = None,
    enabled: bool = True,
) -> None:
    domain = f"{tag}.example.com"
    fields: dict[str, Any] = {
        "industry_pack": pack,
        "name": f"Source {tag}",
        "domain": domain,
        "url": f"https://{domain}/",
        "feed_url": f"https://{domain}/feed.xml" if mode == "feed" else None,
        "fetch_mode": mode,
        "tier": 1,
        "role": "news",
        "locales": ["pt-BR"],
        "topics": [],
        "enabled": enabled,
    }
    if workspace_id is None:
        db.upsert_pack_source(conn, **fields)
    else:
        db.create_source(conn, workspace_id=workspace_id, **fields)


def _seed(conn: psycopg.Connection[Any]) -> tuple[dict[str, Any], str]:
    """Seed two packs and a workspace of pack A; return the workspace seed and the tag."""
    tag = uuid.uuid4().hex[:8]
    pack_a, pack_b = f"pack-a-{tag}", f"pack-b-{tag}"
    seeded = seed_run(conn, industry_pack=pack_a)
    ws_id = seeded["workspace_id"]
    _add(conn, pack_a, f"a-feed-{tag}", "feed")
    _add(conn, pack_a, f"a-search-{tag}", "site_search")
    _add(conn, pack_a, f"a-off-{tag}", "feed", enabled=False)
    _add(conn, pack_b, f"b-feed-{tag}", "feed")
    _add(conn, pack_b, f"b-search-{tag}", "site_search")
    _add(conn, pack_a, f"own-feed-{tag}", "feed", workspace_id=ws_id)
    _add(conn, pack_a, f"own-off-{tag}", "site_search", workspace_id=ws_id, enabled=False)
    return seeded, tag


def _collect(conn: psycopg.Connection[Any], seeded: dict[str, Any]) -> _Spy:
    spy = _Spy()
    research.collect(
        conn,
        seeded["run"],
        feed_adapter=spy,
        news_search_adapter=spy,
        extractor_adapter=spy,
    )
    return spy


def test_run_fetches_no_source_of_another_pack(db_conn: psycopg.Connection[Any]) -> None:
    seeded, tag = _seed(db_conn)
    spy = _collect(db_conn, seeded)
    assert spy.feeds == {
        f"https://a-feed-{tag}.example.com/feed.xml",
        f"https://own-feed-{tag}.example.com/feed.xml",
    }
    assert spy.queries == {f"site:a-search-{tag}.example.com"}


def test_one_mode_collection_skips_other_packs(db_conn: psycopg.Connection[Any]) -> None:
    seeded, tag = _seed(db_conn)
    spy = _Spy()
    research.collect_feed_sources(
        db_conn,
        workspace_id=seeded["workspace_id"],
        run_id=seeded["run"]["id"],
        since=None,
        feed_adapter=spy,
        extractor_adapter=spy,
    )
    assert spy.feeds == {
        f"https://a-feed-{tag}.example.com/feed.xml",
        f"https://own-feed-{tag}.example.com/feed.xml",
    }


def test_run_reads_the_enabled_sources_settings_lists(db_conn: psycopg.Connection[Any]) -> None:
    seeded, _tag = _seed(db_conn)
    listed = [
        s
        for s in services.list_sources(
            db_conn, workspace_id=seeded["workspace_id"], user_id=seeded["user_id"]
        )
        if s["enabled"]
    ]
    feeds = {s["feed_url"] for s in listed if s["fetch_mode"] == "feed"}
    queries = {f"site:{s['domain']}" for s in listed if s["fetch_mode"] == "site_search"}
    assert len(feeds) == 2
    assert len(queries) == 1
    spy = _collect(db_conn, seeded)
    assert (spy.feeds, spy.queries) == (feeds, queries)


def test_collection_for_an_unknown_workspace_is_refused(db_conn: psycopg.Connection[Any]) -> None:
    spy = _Spy()
    with pytest.raises(ValueError, match="not found"):
        research.collect_feed_sources(
            db_conn,
            workspace_id=uuid.uuid4(),
            run_id=uuid.uuid4(),
            since=None,
            feed_adapter=spy,
            extractor_adapter=spy,
        )


def test_a_run_with_no_sources_logs_a_warning(
    db_conn: psycopg.Connection[Any], caplog: pytest.LogCaptureFixture
) -> None:
    pack = f"pack-empty-{uuid.uuid4().hex[:8]}"
    seeded = seed_run(db_conn, industry_pack=pack)
    with caplog.at_level(logging.WARNING):
        _collect(db_conn, seeded)
    warnings = [r.getMessage() for r in caplog.records if r.levelno == logging.WARNING]
    assert [m for m in warnings if pack in m and "seed-sources" in m] != []
