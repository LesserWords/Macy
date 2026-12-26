"""A password that a person sets has 12 to 256 characters; older passwords keep working."""

from __future__ import annotations

import uuid
from typing import Any

import psycopg
import pytest
from cryptography.fernet import Fernet
from starlette.testclient import TestClient

from engine import cli, passwords, services
from engine.api.app import create_api_app
from tests import test_m16_01_admin_api as admin_api
from tests.test_m16_02_join_api import _invite, _roles
from tests.test_onboarding import isolated_empty_db

assert isolated_empty_db  # fixture imported for pytest
team = admin_api.team
OLDER = "short"
RULE = "Password must have 12 to 256 characters, and not only spaces."


@pytest.mark.parametrize("character", ["ç", "\U0001f600"])
@pytest.mark.parametrize("length", [1, 6, 11, 257])
def test_password_of_another_length_is_refused(length: int, character: str) -> None:
    with pytest.raises(ValueError, match=RULE):
        passwords.hash_password(character * length)


def test_blank_password_is_refused() -> None:
    with pytest.raises(ValueError, match=RULE):
        passwords.hash_password(" " * 12)


@pytest.mark.parametrize("character", ["ç", "\U0001f600"])
@pytest.mark.parametrize("length", [12, 256])
def test_password_at_a_limit_is_accepted(length: int, character: str) -> None:
    password = character * length
    assert passwords.verify_password(password, passwords.hash_password(password))


@pytest.mark.usefixtures("isolated_empty_db")
def test_setup_refuses_a_short_password(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.setenv("APP_ENCRYPTION_KEY", Fernet.generate_key().decode())
    answers = {"email": "a@b.example", "workspace_name": "A", "workspace_slug": "a-ws"}
    with TestClient(create_api_app()) as client:
        for password in ("", "elevenchars"):
            sent = answers | {"password": password}
            refused = client.post("/api/v1/auth/setup", json=sent)
            assert refused.status_code == 400
            assert refused.json()["code"] == "PASSWORD_LENGTH"
            assert refused.json()["user_message"] == RULE
        assert client.get("/api/v1/auth/setup").json()["needed"] is True


@pytest.mark.usefixtures("isolated_empty_db")
@pytest.mark.parametrize("length", [12, 256])
def test_setup_applies_the_limits(monkeypatch: pytest.MonkeyPatch, length: int) -> None:
    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.setenv("APP_ENCRYPTION_KEY", Fernet.generate_key().decode())
    sent = {"email": "a@b.example", "workspace_name": "A", "workspace_slug": "a-ws"}
    with TestClient(create_api_app()) as client:
        refused = client.post("/api/v1/auth/setup", json=sent | {"password": "a" * 257})
        assert (refused.status_code, refused.json()["code"]) == (400, "PASSWORD_LENGTH")
        assert client.get("/api/v1/auth/setup").json()["needed"] is True
        accepted = client.post("/api/v1/auth/setup", json=sent | {"password": "a" * length})
        assert accepted.status_code == 200
        assert client.get("/api/v1/auth/setup").json()["needed"] is False


def test_invite_refuses_a_short_password_for_a_new_account(
    team: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    email = f"new-{uuid.uuid4().hex[:6]}@example.com"
    token = _invite(team, email)
    with admin_api._client(monkeypatch) as client:
        sent = {"token": token, "password": "elevenchars"}
        refused = client.post("/api/v1/auth/invite/accept", json=sent)
        assert refused.status_code == 400
        assert refused.json()["code"] == "PASSWORD_LENGTH"
        assert services.get_user_by_email(email=email) is None

        sent["password"] = "twelve-chars"  # noqa: S105
        assert client.post("/api/v1/auth/invite/accept", json=sent).status_code == 200


@pytest.mark.parametrize("length", [12, 256])
def test_invite_applies_the_limits(
    team: dict[str, Any], monkeypatch: pytest.MonkeyPatch, length: int
) -> None:
    email = f"new-{uuid.uuid4().hex[:6]}@example.com"
    token = _invite(team, email)
    with admin_api._client(monkeypatch) as client:
        sent = {"token": token, "password": "a" * 257}
        refused = client.post("/api/v1/auth/invite/accept", json=sent)
        assert (refused.status_code, refused.json()["code"]) == (400, "PASSWORD_LENGTH")
        assert services.get_user_by_email(email=email) is None

        sent["password"] = "a" * length
        assert client.post("/api/v1/auth/invite/accept", json=sent).status_code == 200


def test_account_with_an_older_password_signs_in_and_joins(
    team: dict[str, Any], db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    slug = f"ws-older-{uuid.uuid4().hex[:8]}"
    services.create_workspace(db_conn, slug=slug, name="Older")
    email = f"older-{uuid.uuid4().hex[:6]}@example.com"
    owner = services.add_workspace_owner(db_conn, workspace_slug=slug, email=email)
    with monkeypatch.context() as older:
        older.setattr(passwords, "MIN_PASSWORD_LENGTH", 1, raising=False)
        services.set_local_password(db_conn, user_id=owner["user"]["user_id"], password=OLDER)
    db_conn.commit()
    token = _invite(team, email, role="viewer")
    with admin_api._client(monkeypatch) as client:
        signed_in = client.post("/api/v1/auth/login", json={"email": email, "password": OLDER})
        assert signed_in.status_code == 200
        client.cookies.clear()
        sent = {"token": token, "password": OLDER}
        assert client.post("/api/v1/auth/invite/accept", json=sent).status_code == 200
        assert _roles(client)[str(team["workspace_id"])] == "viewer"


@pytest.mark.usefixtures("isolated_empty_db")
def test_cli_init_refuses_a_short_password(capsys: pytest.CaptureFixture[str]) -> None:
    args = ["init", "--email", "a@b.example", "--password", "elevenchars", "--non-interactive"]
    assert cli.main(args) == 1
    assert capsys.readouterr().err == f"Error: {RULE}\n"
    assert services.needs_first_boot_wizard() is True


@pytest.mark.usefixtures("isolated_empty_db")
@pytest.mark.parametrize("length", [12, 256])
def test_cli_init_applies_the_limits(capsys: pytest.CaptureFixture[str], length: int) -> None:
    args = ["init", "--email", "a@b.example", "--non-interactive", "--password"]
    assert cli.main([*args, "a" * 257]) == 1
    assert capsys.readouterr().err == f"Error: {RULE}\n"
    assert services.needs_first_boot_wizard() is True
    assert cli.main([*args, "a" * length]) == 0
    assert services.needs_first_boot_wizard() is False


def test_cli_init_help_names_the_limits(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit):
        cli.main(["init", "--help"])
    assert "12 to 256 characters" in " ".join(capsys.readouterr().out.split())


@pytest.mark.usefixtures("isolated_empty_db")
def test_cli_init_on_a_used_database_prints_the_reason(capsys: pytest.CaptureFixture[str]) -> None:
    args = ["init", "--email", "a@b.example", "--password", "twelve-chars", "--non-interactive"]
    assert cli.main(args) == 0
    capsys.readouterr()
    try:
        code = cli.main(args)
    except PermissionError:
        code = -1
    assert code == 1
    assert "already exists" in capsys.readouterr().err
