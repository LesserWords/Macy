"""M18-06 S13 Red->Green tests: published inventory and sitemap import in Studio (#142)."""

from __future__ import annotations

import email.message
import http.client
import io
import socket
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path
from typing import Any

import psycopg
import pytest
from starlette.testclient import TestClient

from engine import db, safe_http, services, sitemap
from tests.test_m16_01_admin_api import _client, _login, team  # noqa: F401 - pytest fixture
from tests.test_schema_constraints import _create_user, _seed_draft_chain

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


def test_import_sitemap_route_admin_only(
    team: dict[str, Any],  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
    fetch_spy: list[dict[str, Any]],
) -> None:
    ws = str(team["workspace_id"])
    body = {
        "workspace_id": ws,
        "url": "https://blog.example.com/sitemap.xml",
        "fetch_titles": True,
        "is_production": False,  # a client value is never forwarded
    }
    for role in ("editor", "viewer"):
        with _client(monkeypatch) as client:
            resp = client.post(IMPORT, json=body, headers=_login(client, team[f"{role}_email"]))
        assert resp.status_code == 403, role
        assert resp.json()["code"] == "PERMISSION_DENIED", role
    assert fetch_spy == []

    with _client(monkeypatch) as client:
        resp = client.post(IMPORT, json=body, headers=_login(client, team["admin_email"]))
    assert resp.status_code == 200, resp.text
    assert resp.json() == {"total": 2, "inserted": 2, "updated": 0, "skipped": 0}
    assert [(c["url"], c["is_production"], c["fetch_titles"]) for c in fetch_spy] == [
        ("https://blog.example.com/sitemap.xml", True, True)
    ]


def test_list_publications_is_workspace_scoped(
    team: dict[str, Any],  # noqa: F811
    db_conn: psycopg.Connection[Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    ws = team["workspace_id"]
    other = services.create_workspace(db_conn, slug=f"ws-s13-{uuid.uuid4().hex[:8]}", name="Other")
    _publish(db_conn, ws, "https://blog.example.com/post-1")
    _publish(db_conn, other["workspace_id"], "https://other.example.com/not-mine")
    db_conn.commit()
    with _client(monkeypatch) as client:
        _login(client, team["viewer_email"])
        listed = client.get(f"/api/v1/publications?workspace_id={ws}")
        foreign = client.get(f"/api/v1/publications?workspace_id={other['workspace_id']}")
    assert [
        p["url"]
        for p in services.list_publications(db_conn, workspace_id=ws, user_id=team["viewer"])
    ] == ["https://blog.example.com/post-1"]
    assert listed.status_code == 200, listed.text
    items = listed.json()["items"]
    assert [i["url"] for i in items] == ["https://blog.example.com/post-1"]
    assert all("response" not in i and "error" not in i for i in items)
    assert foreign.status_code == 403


def test_import_sitemap_fetch_failure_is_plain(
    team: dict[str, Any],  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def _down(url: str, **_: Any) -> list[dict[str, Any]]:
        raise RuntimeError(f"Failed to fetch sitemap {url}: HTTP 404")

    monkeypatch.setattr(sitemap, "fetch_sitemap_articles", _down)
    body = {"workspace_id": str(team["workspace_id"]), "url": "https://blog.example.com/x.xml"}
    with _client(monkeypatch) as client:
        resp = client.post(IMPORT, json=body, headers=_login(client, team["admin_email"]))
    assert resp.status_code == 502
    assert resp.json()["code"] == "SITEMAP_FETCH_FAILED"


def test_import_sitemap_refuses_private_address(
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
            assert resp.json()["code"] == "UNSAFE_URL", url
            assert "10.0.0" not in resp.text and "169.254" not in resp.text, url
        listed = client.get(f"/api/v1/publications?workspace_id={ws}").json()["items"]
    assert fetched == []
    assert listed == []


# --- Review round 2: caps, nested targets, publisher rows, error mapping, real count ---

PUBLIC_IP = "93.184.215.14"
HOSTS = {
    "blog.example.com": PUBLIC_IP,
    "other.example.com": PUBLIC_IP,
    "rebind.example.com": "10.0.0.5",
}


def _urlset(*locs: str) -> bytes:
    rows = "".join(f"<url><loc>{loc}</loc></url>" for loc in locs)
    return f'<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{rows}</urlset>'.encode()


def _index(*locs: str) -> bytes:
    rows = "".join(f"<sitemap><loc>{loc}</loc></sitemap>" for loc in locs)
    return f'<sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{rows}</sitemapindex>'.encode()


class _Resp:
    def __init__(self, body: bytes) -> None:
        self.status = 200
        self.headers = email.message.Message()
        self._body = io.BytesIO(body)

    def read(self, n: int = -1) -> bytes:
        return self._body.read(n)

    def close(self) -> None:
        return None


@pytest.fixture
def web(monkeypatch: pytest.MonkeyPatch) -> tuple[dict[str, bytes], list[str]]:
    """Public test web: pages by URL; every outbound request is recorded."""
    pages: dict[str, bytes] = {}
    requested: list[str] = []

    real_resolve = socket.getaddrinfo

    def _resolve(host: str, *args: Any, **kwargs: Any) -> list[Any]:
        if host in HOSTS:
            return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (HOSTS[host], 443))]
        if host.endswith("example.com"):
            raise socket.gaierror(host)
        return real_resolve(host, *args, **kwargs)  # the test database host

    def _fetch(req: Any, **_: Any) -> _Resp:
        requested.append(req.full_url)
        if req.full_url not in pages:
            raise urllib.error.HTTPError(
                req.full_url, 404, "Not Found", email.message.Message(), io.BytesIO(b"")
            )
        return _Resp(pages[req.full_url])

    monkeypatch.setattr(socket, "getaddrinfo", _resolve)
    monkeypatch.setattr(safe_http, "_execute_request", _fetch)
    return pages, requested


def _import(
    bed: dict[str, Any], monkeypatch: pytest.MonkeyPatch, url: str, *, fetch_titles: bool = False
) -> Any:
    from engine.api.app import create_api_app

    monkeypatch.setenv("APP_ENV", "development")
    with TestClient(create_api_app(), raise_server_exceptions=False) as client:
        body = {"workspace_id": str(bed["workspace_id"]), "url": url, "fetch_titles": fetch_titles}
        return client.post(IMPORT, json=body, headers=_login(client, bed["admin_email"]))


ROOT = "https://blog.example.com/sitemap.xml"


def test_m18_06_sitemap_nested_private_targets_are_never_fetched(
    team: dict[str, Any],  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
    web: tuple[dict[str, bytes], list[str]],
) -> None:
    pages, requested = web
    pages[ROOT] = _index(
        "https://10.0.0.5/s.xml",
        "https://169.254.169.254/s.xml",
        "https://[fd00:ec2::254]/s.xml",
        "https://rebind.example.com/s.xml",
        "https://blog.example.com/posts.xml",
    )
    pages["https://blog.example.com/posts.xml"] = _urlset(
        "https://169.254.169.254/", "https://[::1]/", "https://blog.example.com/a"
    )
    pages["https://blog.example.com/a"] = b"<title>Post A</title>"
    resp = _import(team, monkeypatch, ROOT, fetch_titles=True)
    assert resp.status_code == 200, resp.text
    assert resp.json()["total"] == 3
    assert requested == [ROOT, "https://blog.example.com/posts.xml", "https://blog.example.com/a"]


def test_m18_06_sitemap_same_host_redirect_to_private_address_is_refused(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        socket,
        "getaddrinfo",
        lambda host, *_a, **_k: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("10.0.0.5", 443))],
    )
    handler = safe_http.SafeRedirectHandler(initial_host="blog.example.com", is_production=True)
    req = urllib.request.Request("https://blog.example.com/sitemap.xml")  # noqa: S310
    with pytest.raises(safe_http.BlockedIPError):
        handler.redirect_request(
            req, None, 302, "Found", email.message.Message(), "https://blog.example.com/x"
        )


def test_m18_06_sitemap_caps_children_titles_and_hosts(
    team: dict[str, Any],  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
    web: tuple[dict[str, bytes], list[str]],
) -> None:
    pages, requested = web
    children = [f"https://blog.example.com/s{n}.xml" for n in range(60)]
    pages[ROOT] = _index(*children)
    for n, child in enumerate(children):
        pages[child] = _urlset(*(f"https://blog.example.com/p{n}-{k}" for k in range(5)))
    pages["https://blog.example.com/s0.xml"] = _urlset(
        *(f"https://blog.example.com/p0-{k}" for k in range(5)), "https://other.example.com/x"
    )
    resp = _import(team, monkeypatch, ROOT, fetch_titles=True)
    assert resp.status_code == 200, resp.text
    sitemaps = [u for u in requested if u.endswith(".xml")]
    pages_read = [u for u in requested if not u.endswith(".xml")]
    assert len(sitemaps) == 1 + 50  # the index and at most 50 child sitemaps
    assert len(pages_read) == 200  # at most 200 title fetches
    assert "https://other.example.com/x" not in requested  # titles only on the sitemap's host


def test_m18_06_sitemap_caps_urls(
    team: dict[str, Any],  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
    web: tuple[dict[str, bytes], list[str]],
) -> None:
    pages, _ = web
    pages[ROOT] = _urlset(*(f"https://blog.example.com/p{n}" for n in range(5_001)))
    resp = _import(team, monkeypatch, ROOT)
    assert resp.status_code == 400, resp.text
    assert "5000" in resp.json()["user_message"]


def test_m18_06_sitemap_deadline_and_dead_children_fail_plainly(
    team: dict[str, Any],  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
    web: tuple[dict[str, bytes], list[str]],
) -> None:
    pages, _ = web
    pages[ROOT] = _index(
        "https://blog.example.com/gone-1.xml", "https://blog.example.com/gone-2.xml"
    )
    dead = _import(team, monkeypatch, ROOT)
    assert dead.status_code == 502, dead.text
    assert dead.json()["code"] == "SITEMAP_FETCH_FAILED"

    pages[ROOT] = _urlset("https://blog.example.com/a")
    monkeypatch.setattr(sitemap, "DEADLINE_SECONDS", -1.0, raising=False)
    late = _import(team, monkeypatch, ROOT)
    assert late.status_code == 502, late.text
    assert late.json()["code"] == "SITEMAP_FETCH_FAILED"


@pytest.mark.parametrize(
    "exc",
    [
        http.client.RemoteDisconnected("closed"),
        http.client.IncompleteRead(b""),
        ConnectionResetError("reset"),
    ],
    ids=["remote_disconnected", "incomplete_read", "connection_reset"],
)
def test_m18_06_sitemap_network_errors_are_plain(
    team: dict[str, Any],  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
    exc: Exception,
) -> None:
    def _boom(url: str, **_: Any) -> list[dict[str, Any]]:
        raise exc

    monkeypatch.setattr(sitemap, "fetch_sitemap_articles", _boom)
    resp = _import(team, monkeypatch, ROOT)
    assert resp.status_code == 502
    assert resp.json()["code"] == "SITEMAP_FETCH_FAILED"


def test_m18_06_sitemap_import_keeps_publisher_rows(
    team: dict[str, Any],  # noqa: F811
    db_conn: psycopg.Connection[Any],
    monkeypatch: pytest.MonkeyPatch,
    web: tuple[dict[str, bytes], list[str]],
) -> None:
    ws = team["workspace_id"]
    db.create_publication(
        db_conn,
        workspace_id=ws,
        url="https://blog.example.com/real",
        title="Real title",
        destination="wordpress",
        response={"id": 7},
    )
    db_conn.commit()
    pages, _ = web
    pages[ROOT] = _urlset("https://blog.example.com/real", "https://blog.example.com/new")
    resp = _import(team, monkeypatch, ROOT)
    assert resp.status_code == 200, resp.text
    assert resp.json()["inserted"] == 1
    row = db.get_publication_by_url(db_conn, workspace_id=ws, url="https://blog.example.com/real")
    assert row is not None
    assert (row["destination"], row["title"], row["response"]) == (
        "wordpress",
        "Real title",
        {"id": 7},
    )


def test_m18_06_sitemap_row_gives_way_to_a_real_publication(
    db_conn: psycopg.Connection[Any],
) -> None:
    with db_conn.cursor() as cur:
        user_id = _create_user(cur, "s13-pub")
        ws, _doc, brief = _seed_draft_chain(cur, "s13-pub", user_id)
        cur.execute(
            """
            INSERT INTO drafts (workspace_id, brief_id, revision, status, prompt_version,
                                schema_version, payload)
            VALUES (%s, %s, 0, 'approved', 'write_blog.md:v1', 1, '{"title": "D"}')
            RETURNING id
            """,
            (ws, brief),
        )
        row = cur.fetchone()
        assert row is not None
        draft_id = row[0]
    url = "https://blog.example.com/same"
    db.create_publication(db_conn, workspace_id=ws, url=url, title="From sitemap")
    published = db.upsert_draft_publication(
        db_conn,
        workspace_id=ws,
        draft_id=draft_id,
        destination="wordpress",
        mode="live",
        status="published",
        title="D",
        url=url,
    )
    assert published["destination"] == "wordpress"
    rows = [p for p in db.list_publications(db_conn, workspace_id=ws) if p["url"] == url]
    assert [(p["destination"], p["draft_id"]) for p in rows] == [("wordpress", draft_id)]


def test_m18_06_sitemap_list_returns_the_real_total(
    team: dict[str, Any],  # noqa: F811
    db_conn: psycopg.Connection[Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    for n in range(101):
        _publish(db_conn, team["workspace_id"], f"https://blog.example.com/t{n}")
    db_conn.commit()
    with _client(monkeypatch) as client:
        _login(client, team["viewer_email"])
        out = client.get(f"/api/v1/publications?workspace_id={team['workspace_id']}").json()
    assert len(out["items"]) == 100
    assert out.get("total") == 101


# --- Security review: cross-host children, one child budget, slow drip, title scan bound ---


def test_m18_06_sitemap_children_stay_on_host_under_one_budget(
    team: dict[str, Any],  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
    web: tuple[dict[str, bytes], list[str]],
) -> None:
    pages, requested = web
    nested = "https://blog.example.com/nested.xml"
    pages[ROOT] = _index("https://other.example.com/s.xml", nested)
    pages["https://other.example.com/s.xml"] = _urlset("https://other.example.com/x")
    grandchildren = [f"https://blog.example.com/g{n}.xml" for n in range(60)]
    pages[nested] = _index(*grandchildren)
    for n, child in enumerate(grandchildren):
        pages[child] = _urlset(f"https://blog.example.com/p{n}")
    resp = _import(team, monkeypatch, ROOT)
    assert resp.status_code == 200, resp.text
    assert not any("other.example.com" in u for u in requested)
    assert len(requested) == 1 + 50  # the index, then 50 children in total across levels


class _DripResp(_Resp):
    def read(self, n: int = -1) -> bytes:
        time.sleep(0.02)
        return self._body.read(1)


def test_m18_06_sitemap_slow_drip_meets_the_deadline(
    team: dict[str, Any],  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
    web: tuple[dict[str, bytes], list[str]],
) -> None:
    real_fetch = sitemap.fetch_sitemap_articles
    fetch_started: list[float] = []

    def _timed(*args: Any, **kwargs: Any) -> Any:
        fetch_started.append(time.monotonic())
        return real_fetch(*args, **kwargs)

    monkeypatch.setattr(
        safe_http, "_execute_request", lambda req, **_: _DripResp(_urlset(f"{ROOT}/a"))
    )
    monkeypatch.setattr(sitemap, "fetch_sitemap_articles", _timed)
    monkeypatch.setattr(sitemap, "DEADLINE_SECONDS", 0.3)
    resp = _import(team, monkeypatch, ROOT)
    assert resp.status_code == 502, resp.text
    assert resp.json()["code"] == "SITEMAP_FETCH_FAILED"
    # Timed from where the deadline starts: app import, startup and login are outside it (#254).
    assert len(fetch_started) == 1
    assert time.monotonic() - fetch_started[0] < 1.5


def test_m18_06_sitemap_title_scan_is_bounded() -> None:
    late = "x" * 70_000 + "<title>Late</title>"
    assert sitemap.extract_title_from_html(late) is None
    assert sitemap.extract_title_from_html("<title>Early</title>" + late) == "Early"


def test_m18_06_sitemap_child_past_the_deadline_stops_the_import(
    team: dict[str, Any],  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
    web: tuple[dict[str, bytes], list[str]],
) -> None:
    pages, _ = web
    slow_child = "https://blog.example.com/slow.xml"
    pages[ROOT] = _index(slow_child, "https://blog.example.com/fast.xml")
    pages[slow_child] = _urlset("https://blog.example.com/a")
    pages["https://blog.example.com/fast.xml"] = _urlset("https://blog.example.com/b")
    fake = safe_http._execute_request

    def _slow(req: Any, **kwargs: Any) -> Any:
        if req.full_url == slow_child:
            time.sleep(0.5)
        return fake(req, **kwargs)

    monkeypatch.setattr(safe_http, "_execute_request", _slow)
    monkeypatch.setattr(sitemap, "DEADLINE_SECONDS", 0.3)
    resp = _import(team, monkeypatch, ROOT)
    assert resp.status_code == 502, resp.text  # not a partial import of fast.xml
    assert resp.json()["code"] == "SITEMAP_FETCH_FAILED"


def test_m18_06_sitemap_url_cap_counts_across_children(
    team: dict[str, Any],  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
    web: tuple[dict[str, bytes], list[str]],
) -> None:
    pages, requested = web
    children = [f"https://blog.example.com/s{n}.xml" for n in range(3)]
    pages[ROOT] = _index(*children)
    for n, child in enumerate(children):
        pages[child] = _urlset(*(f"https://blog.example.com/p{n}-{k}" for k in range(2_600)))
    resp = _import(team, monkeypatch, ROOT)
    assert resp.status_code == 400, resp.text
    assert "5000" in resp.json()["user_message"]
    assert children[2] not in requested  # stopped reading once past the cap


def test_m18_06_sitemap_a_child_socket_timeout_skips_only_that_child(
    team: dict[str, Any],  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
    web: tuple[dict[str, bytes], list[str]],
) -> None:
    pages, _ = web
    stuck = "https://blog.example.com/stuck.xml"
    pages[ROOT] = _index(stuck, "https://blog.example.com/ok.xml")
    pages["https://blog.example.com/ok.xml"] = _urlset("https://blog.example.com/b")
    fake = safe_http._execute_request

    def _stuck(req: Any, **kwargs: Any) -> Any:
        if req.full_url == stuck:
            raise TimeoutError("timed out")  # a socket timeout, not the import deadline
        return fake(req, **kwargs)

    monkeypatch.setattr(safe_http, "_execute_request", _stuck)
    resp = _import(team, monkeypatch, ROOT)
    assert resp.status_code == 200, resp.text
    assert resp.json()["total"] == 1
