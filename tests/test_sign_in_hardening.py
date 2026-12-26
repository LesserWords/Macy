"""Uniform sign-in failure, validation answers without the body and a request size limit."""

from __future__ import annotations

import base64
import hashlib
import json
import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import psycopg
import pytest
from starlette.testclient import TestClient

from engine import db, passwords
from engine.api.app import create_api_app
from engine.api.deps import SESSION_COOKIE_NAME
from engine.api.routes_auth import GOOGLE_FLOW_COOKIE
from tests import test_m15_05_google_sign_in as google
from tests import test_m16_01_admin_api as admin_api

team = admin_api.team
LOGIN = "/api/v1/auth/login"
LIMIT = 2 * 1024 * 1024
ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def client() -> Iterator[TestClient]:
    with TestClient(create_api_app(env={}), raise_server_exceptions=False) as test_client:
        yield test_client


def _user(conn: psycopg.Connection[Any], password: str | None) -> str:
    email = f"u-{uuid.uuid4().hex[:8]}@example.com"
    user = db.create_or_get_user(conn, email=email, name="User")
    if password is not None:
        hashed = passwords.hash_password(password)
        db.set_user_password_hash(conn, user_id=user["user_id"], password_hash=hashed)
    conn.commit()
    return email


def _answer(answer: Any) -> tuple[int, str, dict[str, str]]:
    headers = {name: value for name, value in answer.headers.items() if name != "date"}
    return answer.status_code, answer.text, headers


def test_failed_sign_in_costs_the_same_for_each_reason(
    client: TestClient, db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    emails = [
        _user(db_conn, uuid.uuid4().hex),
        _user(db_conn, None),
        f"nobody-{uuid.uuid4().hex[:8]}@example.com",
    ]
    iterations: list[int] = []
    real = hashlib.pbkdf2_hmac

    def _counted(name: str, password: bytes, salt: bytes, count: int) -> bytes:
        iterations.append(count)
        return real(name, password, salt, count)

    monkeypatch.setattr("engine.passwords.hashlib.pbkdf2_hmac", _counted)
    seen = []
    for email in emails:
        iterations.clear()
        answer = client.post(LOGIN, json={"email": email, "password": uuid.uuid4().hex})
        seen.append((*_answer(answer), tuple(iterations)))
    assert seen[0][0] == 401
    assert seen[0][3] == (passwords.PBKDF2_ITERATIONS,)
    assert seen[1:] == [seen[0], seen[0]]


def test_locked_sign_in_is_the_same_for_a_known_and_an_unknown_email(
    client: TestClient, db_conn: psycopg.Connection[Any]
) -> None:
    seen = []
    for email in (_user(db_conn, uuid.uuid4().hex), f"nobody-{uuid.uuid4().hex[:8]}@example.com"):
        for _ in range(passwords.MAX_FAILED_ATTEMPTS):
            passwords.record_local_login_failure(email)
        answer = client.post(LOGIN, json={"email": email, "password": uuid.uuid4().hex})
        seen.append(_answer(answer))
    assert seen[0][0] == 401
    assert seen[1] == seen[0]


@pytest.mark.parametrize("known", [True, False])
def test_no_database_connection_is_open_during_the_password_check(
    client: TestClient,
    db_conn: psycopg.Connection[Any],
    monkeypatch: pytest.MonkeyPatch,
    known: bool,
) -> None:
    password = uuid.uuid4().hex
    email = _user(db_conn, password) if known else f"nobody-{uuid.uuid4().hex[:8]}@example.com"
    opened: list[psycopg.Connection[Any]] = []
    closed_at_check: list[list[bool]] = []
    connect, check = db.get_connection, hashlib.pbkdf2_hmac

    def _connect(*args: Any) -> psycopg.Connection[Any]:
        opened.append(connect(*args))
        return opened[-1]

    def _check(*args: Any) -> bytes:
        closed_at_check.append([conn.closed for conn in opened])
        return check(*args)

    monkeypatch.setattr("engine.db.get_connection", _connect)
    monkeypatch.setattr("engine.passwords.hashlib.pbkdf2_hmac", _check)
    answer = client.post(LOGIN, json={"email": email, "password": password})
    assert answer.status_code == (200 if known else 401)
    assert closed_at_check == [[True]]


@pytest.mark.parametrize(
    "body",
    [
        json.dumps({"email": "a@example.com", "password": {"text": "submitted-text"}}),
        json.dumps({"password": "submitted-text"}),
        '{"email": "a@example.com", "password": "submitted-text"',
    ],
)
def test_validation_error_does_not_repeat_the_body(client: TestClient, body: str) -> None:
    answer = client.post(LOGIN, content=body, headers={"content-type": "application/json"})
    assert answer.status_code == 422
    assert "submitted-text" not in answer.text
    assert answer.json()["detail"]
    assert all(set(error) == {"loc", "msg", "type"} for error in answer.json()["detail"])


def _brand(**fields: Any) -> dict[str, Any]:
    return {"profile": {"voice": "x", "positioning": "x", **fields}}


def _llm(base_url: str) -> dict[str, Any]:
    return {"plugin": "openai_compat", "settings": {"base_url": base_url}}


@pytest.mark.parametrize(
    ("path", "body", "named"),
    [
        (
            "integrations/publisher",
            {"plugin": "http_webhook", "secrets": {"other": "submitted-text"}},
            "other: ",
        ),
        (
            "integrations/publisher",
            {"plugin": "http_webhook", "settings": {"endpoint_url": "https:///submitted-text"}},
            "'endpoint_url': ",
        ),
        ("integrations/llm", _llm("user:submitted-text@ai.example.com/v1"), "'base_url': "),
        ("integrations/llm", _llm("http://u:submitted-text@a\u2100b.example.com"), "'base_url': "),
        (
            "integrations/llm_local",
            _llm("http://u:submitted-text@10.1.2.3:11434/submitted-text?key=submitted-text"),
            "'base_url': remove the user name and password",
        ),
        (
            "integrations/llm_local",
            _llm("http://10.1.2.3:11434/submitted-text?key=submitted-text"),
            "Local AI host '10.1.2.3' is on a private (LAN) address",
        ),
        ("brand", _brand(voice=["submitted-text"]), "voice: "),
        (
            "brand",
            _brand(prohibited_phrases=["fine", "(?P=submitted-text)"]),
            "Entry 2 of prohibited_phrases ",
        ),
        ("brand/yaml", {"yaml_text": 'positioning: x\nvoice: "submitted-text'}, "line 2"),
        (
            "brand/yaml",
            {"yaml_text": 'positioning: x\nvoice: "submitted-text\nbrand_name: x\n'},
            "starts at line 2, column 8",
        ),
        (
            "brand/yaml",
            {"yaml_text": "positioning: submitted-text\nvoice: 2024-13-45"},
            "a date, a number or a character in it is not valid",
        ),
        ("brand/yaml", {"yaml_text": "positioning: x\nvoice: *submitted-text"}, "aliases (*)"),
        ("brand/yaml", {"yaml_text": "voice: !!int submitted-text"}, "YAML"),
    ],
)
def test_service_validation_error_names_the_field_only(
    team: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
    path: str,
    body: dict[str, Any],
    named: str,
) -> None:
    body = {"workspace_id": str(team["workspace_id"]), **body}
    method = "POST" if path == "brand/yaml" else "PUT"
    with admin_api._client(monkeypatch) as admin:
        headers = admin_api._login(admin, team["admin_email"])
        answer = admin.request(method, f"/api/v1/admin/{path}", json=body, headers=headers)
    assert answer.status_code == 400
    assert "submitted-text" not in answer.text
    assert named in answer.json()["user_message"]


@pytest.mark.parametrize("path", ["login", "brand"])
def test_nul_character_is_refused(
    team: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    path: str,
) -> None:
    ws = str(team["workspace_id"])
    with admin_api._client(monkeypatch) as admin:
        monkeypatch.setattr(admin._transport, "raise_server_exceptions", False)
        headers = admin_api._login(admin, team["admin_email"])
        if path == "login":
            body: dict[str, Any] = {"email": "a\0b@example.com", "password": uuid.uuid4().hex}
            answer = admin.post(LOGIN, json=body)
        else:
            body = {"workspace_id": ws, "profile": {"voice": "a\0b", "positioning": "x"}}
            answer = admin.put("/api/v1/admin/brand", json=body, headers=headers)
        saved = admin.get(f"/api/v1/brand?workspace_id={ws}").json()["brand"]
    assert answer.status_code == 400
    assert "NUL" in answer.json()["user_message"]
    assert "NUL character refused" in caplog.text
    assert saved is None


@pytest.mark.parametrize(
    ("path", "logged"),
    [
        (f"/api/v1/drafts/{uuid.UUID(int=7)}", "GET /api/v1/drafts/{draft_id}"),
        ("/oauth/consent?request_id=x", "GET (no route template)"),
    ],
)
def test_log_of_a_nul_character_names_the_route_only(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture, path: str, logged: str
) -> None:
    def _fail(*_args: object, **_kwargs: object) -> None:
        raise psycopg.DataError("PostgreSQL text fields cannot contain NUL (0x00) bytes")

    monkeypatch.setattr("engine.db.get_session_user", _fail)
    app = create_api_app(env={"DOMAIN": "macy.example.com"})
    with TestClient(app, raise_server_exceptions=False) as studio:
        studio.cookies.set(SESSION_COOKIE_NAME, "x")
        params = {"workspace_id": str(uuid.uuid4())} if "drafts" in path else None
        answer = studio.get(path, params=params)
    assert answer.status_code == 400
    assert f"NUL character refused: {logged}" in caplog.messages


def test_other_database_errors_stay_errors(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    def _fail(**_kwargs: object) -> None:
        raise psycopg.errors.NumericValueOutOfRange("out of range")

    monkeypatch.setattr("engine.db.get_user_auth_by_email", lambda *_a, **k: _fail(**k))
    answer = client.post(LOGIN, json={"email": "a@example.com", "password": uuid.uuid4().hex})
    assert answer.status_code == 500


def test_google_cookie_that_cannot_be_read(monkeypatch: pytest.MonkeyPatch) -> None:
    nested = base64.urlsafe_b64encode(b"[" * 50_000).decode()
    with google._client(google.GOOGLE_ENV) as studio:
        headers = {"cookie": f"{GOOGLE_FLOW_COOKIE}={nested}"}
        monkeypatch.setattr(studio._transport, "raise_server_exceptions", False)
        answer = studio.get(
            "/api/v1/auth/google/callback",
            params={"code": "c", "state": "s"},
            headers=headers,
            follow_redirects=False,
        )
    assert answer.status_code == 302
    assert answer.headers["location"] == "/?login_error=google_failed"


def test_csrf_token_that_is_not_ascii_is_refused(client: TestClient) -> None:
    answer = client.post(
        "/api/v1/auth/logout",
        headers={b"cookie": b"macy_csrf=t\xe9", b"x-csrf-token": b"t\xe8"},
    )
    assert answer.status_code == 403
    assert answer.json()["code"] == "CSRF_INVALID"


@pytest.mark.parametrize("declared", [True, False])
def test_body_over_the_limit_is_refused(client: TestClient, declared: bool) -> None:
    def _parts() -> Iterator[bytes]:
        for _ in range(33):
            yield b" " * 65_536

    content: Any = b" " * (LIMIT + 1) if declared else _parts()
    answer = client.post(LOGIN, content=content, headers={"content-type": "application/json"})
    assert answer.status_code == 413


def test_longest_article_is_under_the_limit(client: TestClient) -> None:
    body = json.dumps({"email": "a@example.com", "text": "\u00e9" * 200_000})
    assert len(body) > 1_000_000
    answer = client.post(LOGIN, content=body, headers={"content-type": "application/json"})
    assert answer.status_code == 422


@pytest.mark.parametrize("path", ["infra/Caddyfile", "infra/railway/Caddyfile"])
def test_caddyfiles_have_the_limit_of_the_api(path: str) -> None:
    lines = (ROOT / path).read_text(encoding="utf-8").split()
    assert "max_size" in lines
    assert lines[lines.index("max_size") + 1] == f"{LIMIT // 1024 // 1024}MiB"
