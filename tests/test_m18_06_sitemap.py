"""M18-06 S13 Red->Green tests: published inventory and sitemap import in Studio (#142)."""

from __future__ import annotations

import uuid
from pathlib import Path
from typing import Any

import psycopg
import pytest

from engine import db, safe_http, services, sitemap
from tests.test_m16_01_admin_api import _client, _login, team  # noqa: F401 - pytest fixture

IMPORT = "/api/v1/admin/publications/import-sitemap"
SITEMAP_XML = (
    '<?xml version="1.0"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
    "<url><loc>https://blog.example.com/secret-post</loc></url></urlset>"
)


def _publish(conn: psycopg.Connection[Any], ws_id: uuid.UUID, url: str) -> None:
    db.create_publication(
        conn,
        workspace_id=ws_id,
        url=url,
        title="Post",
        published_at=None,
        mode="live",
        status="published",
        destination="sitemap",
        response={"lastmod": None},
    )


@pytest.fixture
def fetch_spy(monkeypatch: pytest.MonkeyPatch) -> list[dict[str, Any]]:
    calls: list[dict[str, Any]] = []

    def _fake(url: str, **kwargs: Any) -> list[dict[str, Any]]:
        calls.append({"url": url, **kwargs})
        return [
            {
                "url": f"https://blog.example.com/post-{n}",
                "title": f"Post {n}",
                "published_at": None,
                "raw": {"lastmod": None},
            }
            for n in (1, 2)
        ]

    monkeypatch.setattr(sitemap, "fetch_sitemap_articles", _fake)
    return calls


def test_m18_06_sitemap_import_is_production_and_list_is_workspace_scoped(
    team: dict[str, Any],  # noqa: F811
    db_conn: psycopg.Connection[Any],
    monkeypatch: pytest.MonkeyPatch,
    fetch_spy: list[dict[str, Any]],
) -> None:
    ws = str(team["workspace_id"])
    other = services.create_workspace(db_conn, slug=f"ws-s13-{uuid.uuid4().hex[:8]}", name="Other")
    _publish(db_conn, other["workspace_id"], "https://other.example.com/not-mine")
    db_conn.commit()
    with _client(monkeypatch) as client:
        hdrs = _login(client, team["admin_email"])
        resp = client.post(
            IMPORT,
            json={
                "workspace_id": ws,
                "url": "https://blog.example.com/sitemap.xml",
                "fetch_titles": True,
                "is_production": False,
            },
            headers=hdrs,
        )
        assert resp.status_code == 200, resp.text
        assert resp.json() == {"total": 2, "inserted": 2, "updated": 0}

    with _client(monkeypatch) as client:
        _login(client, team["viewer_email"])
        listed = client.get(f"/api/v1/publications?workspace_id={ws}")
        assert listed.status_code == 200, listed.text
        items = listed.json()["items"]
        assert sorted(i["url"] for i in items) == [
            "https://blog.example.com/post-1",
            "https://blog.example.com/post-2",
        ]
        assert all("response" not in i and "error" not in i for i in items)

        foreign = client.get(f"/api/v1/publications?workspace_id={other['workspace_id']}")
        assert foreign.status_code == 403

    assert [(c["url"], c["is_production"], c["fetch_titles"]) for c in fetch_spy] == [
        ("https://blog.example.com/sitemap.xml", True, True)
    ]


@pytest.mark.parametrize("role", ["editor", "viewer"])
def test_m18_06_sitemap_import_refuses_editor_and_viewer(
    team: dict[str, Any],  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
    fetch_spy: list[dict[str, Any]],
    role: str,
) -> None:
    body = {"workspace_id": str(team["workspace_id"]), "url": "https://blog.example.com/s.xml"}
    with _client(monkeypatch) as client:
        resp = client.post(IMPORT, json=body, headers=_login(client, team[f"{role}_email"]))
    assert resp.status_code == 403
    assert resp.json()["code"] == "PERMISSION_DENIED"
    assert fetch_spy == []


def test_m18_06_sitemap_import_refuses_unsafe_targets_before_any_fetch(
    team: dict[str, Any],  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    fetched: list[str] = []
    monkeypatch.setattr(
        safe_http, "_execute_request", lambda req, **_: fetched.append(req.full_url)
    )
    local = tmp_path / "sitemap.xml"
    local.write_text(SITEMAP_XML, encoding="utf-8")
    ws = str(team["workspace_id"])
    targets = [
        "http://169.254.169.254/latest/meta-data/",
        "https://169.254.169.254/latest/meta-data/",
        "http://10.0.0.1/sitemap.xml",
        "https://10.0.0.5/sitemap.xml",
        "http://blog.example.com/sitemap.xml",  # plain HTTP is refused in production mode
        str(local),
        local.as_uri(),
    ]
    with _client(monkeypatch) as client:
        hdrs = _login(client, team["admin_email"])
        for url in targets:
            resp = client.post(IMPORT, json={"workspace_id": ws, "url": url}, headers=hdrs)
            assert resp.status_code == 400, (url, resp.text)
            assert resp.json()["code"] == "INVALID_REQUEST", url
        listed = client.get(f"/api/v1/publications?workspace_id={ws}").json()["items"]
    assert fetched == []
    assert listed == []
