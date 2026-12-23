"""Red test for #316: two packs that list one domain each keep their own shared source."""

from __future__ import annotations

import uuid
from typing import Any

import psycopg
import pytest

from engine import db, research
from tests.concurrency import make_workspace


def _seed(conn: psycopg.Connection[Any], pack: str, domain: str) -> None:
    db.upsert_pack_source(
        conn,
        industry_pack=pack,
        name=f"News of {pack}",
        domain=domain,
        url=f"https://{domain}/",
        feed_url=None,
        fetch_mode="site_search",
        tier=1,
        role="news",
        locales=["pt-BR"],
        topics=[],
    )


@pytest.mark.parametrize("order", [(0, 1), (1, 0)])
def test_each_pack_reads_its_own_source_for_a_shared_domain(
    db_conn: psycopg.Connection[Any], order: tuple[int, int]
) -> None:
    tag = uuid.uuid4().hex[:8]
    domain = f"both-{tag}.example.com"
    packs = [f"pack-a-{tag}", f"pack-b-{tag}"]
    error: psycopg.Error | None = None
    try:
        for index in (*order, order[0]):  # the first pack is seeded again, which adds no row
            _seed(db_conn, packs[index], domain)
    except psycopg.Error as exc:
        error = exc
    assert error is None, f"seeding two packs with one domain failed: {error}"

    for pack in packs:
        ws, _ = make_workspace(db_conn, "i316")
        db_conn.execute("UPDATE workspaces SET industry_pack = %s WHERE id = %s", (pack, ws))
        read = research._list_pack_sources(db_conn, workspace_id=ws)
        assert [s["name"] for s in read if s["domain"] == domain] == [f"News of {pack}"]
