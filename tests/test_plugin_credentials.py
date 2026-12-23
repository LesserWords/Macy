"""Plugin credentials are stored encrypted and no answer, event or webhook shows them."""

from __future__ import annotations

import json
import uuid
from pathlib import Path
from typing import Any

import psycopg
import pytest
from cryptography.fernet import Fernet
from psycopg.types.json import Jsonb

from engine import cli, db, services
from engine.integrations.config import decrypt_secrets, encrypt_secrets
from engine.integrations.gsc import GSCAnalyticsSource
from engine.safe_http import SafeResponse
from tests import test_m16_01_admin_api as admin_api
from tests.test_m16_01_admin_api import _client, _login

team = admin_api.team
APPS = "/api/v1/admin/integrations/analytics_source"
CREDENTIALS = {
    "client_secret": "VALUE-one",
    "refresh_token": "VALUE-two",
    "service_account_json": '{"private_key": "VALUE-three"}',
}
SHOWN = {"site_url": "https://example.com/", "auth_mode": "oauth2", "client_id": "client-1"}


@pytest.fixture
def key(monkeypatch: pytest.MonkeyPatch) -> str:
    value = Fernet.generate_key().decode()
    monkeypatch.setenv("APP_ENCRYPTION_KEY", value)
    monkeypatch.setattr("engine.safe_http.resolve_and_validate_host", lambda host: None)
    return value


@pytest.fixture
def cli_key(db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch, key: str) -> str:
    """The command opens its own connection; other tests' apps must not be in its list."""
    monkeypatch.setenv("DATABASE_URL", db_conn.info.dsn + f" password={db_conn.info.password}")
    db_conn.execute("DELETE FROM workspace_integrations")
    return key


def _command(args: list[str]) -> int:
    try:
        return cli.main(args)
    except SystemExit as exc:  # argparse refused the arguments
        return int(exc.code or 0)


def _stored(conn: psycopg.Connection[Any], ws: uuid.UUID) -> dict[str, Any]:
    row = db.get_workspace_integration(conn, workspace_id=ws, port="analytics_source")
    assert row is not None
    return row


def _put(
    conn: psycopg.Connection[Any],
    who: dict[str, Any],
    settings: dict[str, Any],
    secrets: bytes | None = None,
) -> None:
    """Store a row as given, without the split that a save does."""
    db.upsert_workspace_integration(
        conn,
        workspace_id=who["workspace_id"],
        port="analytics_source",
        plugin="gsc",
        settings=settings,
        secrets=secrets,
        updated_by=who["admin"],
    )


@pytest.mark.parametrize("given_as", ["secrets", "settings"])
def test_saved_credentials_are_encrypted_and_never_shown(
    team: dict[str, Any],
    db_conn: psycopg.Connection[Any],
    monkeypatch: pytest.MonkeyPatch,
    key: str,
    given_as: str,
) -> None:
    ws = team["workspace_id"]
    services.save_subscription(
        workspace_id=ws,
        user_id=team["admin"],
        url="https://receiver.example.com/in",
        event_types=["settings.changed"],
    )
    body: dict[str, Any] = {"settings": dict(SHOWN), "secrets": {}}
    body[given_as] |= CREDENTIALS
    with _client(monkeypatch) as client:
        hdrs = _login(client, team["admin_email"])
        saved = client.put(
            APPS, json={"workspace_id": str(ws), "plugin": "gsc", **body}, headers=hdrs
        )
        assert saved.status_code == 200, saved.text
        _login(client, team["viewer_email"])
        listed = client.get(f"/api/v1/integrations?workspace_id={ws}")
    row = _stored(db_conn, ws)
    assert "VALUE" not in json.dumps(row["settings"])
    assert decrypt_secrets(row["secrets"], key) == CREDENTIALS
    assert "VALUE" not in saved.text + listed.text
    [app] = [i for i in listed.json()["items"] if i["port"] == "analytics_source"]
    assert app["secret_set"] == dict.fromkeys(CREDENTIALS, True)

    sent: list[str] = []

    def _receive(method: str, url: str, **kwargs: Any) -> SafeResponse:
        sent.append(str(kwargs["data"]))
        return SafeResponse(status_code=200, headers={}, content=b"")

    monkeypatch.setattr("engine.safe_http.safe_request", _receive)
    services.deliver_webhooks(workspace_id=ws, batch_size=50)
    events = db.list_events(db_conn, workspace_id=ws, event_type="settings.changed")
    assert "client-1" in "".join(sent)
    assert "VALUE" not in "".join(sent)
    assert "VALUE" not in json.dumps([e["payload"] for e in events])


def test_credential_in_a_stored_setting_is_not_shown_and_is_kept_on_save(
    team: dict[str, Any], db_conn: psycopg.Connection[Any], key: str
) -> None:
    ws = team["workspace_id"]
    _put(db_conn, team, {**SHOWN, **CREDENTIALS})
    [app] = services.list_integrations(db_conn, workspace_id=ws, user_id=team["viewer"])
    assert "VALUE" not in json.dumps(app["settings"])
    assert app["masked_secrets"] == dict.fromkeys(CREDENTIALS, "********")
    services.save_integration(
        db_conn,
        workspace_id=ws,
        user_id=team["admin"],
        port="analytics_source",
        plugin="gsc",
        settings={**SHOWN, "client_id": "client-2"},
        secrets={"refresh_token": "VALUE-new"},
    )
    row = _stored(db_conn, ws)
    assert "VALUE" not in json.dumps(row["settings"])
    assert decrypt_secrets(row["secrets"], key) == {**CREDENTIALS, "refresh_token": "VALUE-new"}
    events = db.list_events(db_conn, workspace_id=ws, event_type="settings.changed")
    assert "VALUE" not in json.dumps([e["payload"] for e in events])


def test_encrypted_value_wins_over_a_setting_on_save(
    team: dict[str, Any], db_conn: psycopg.Connection[Any], key: str
) -> None:
    stored = encrypt_secrets({"refresh_token": "VALUE-newer"}, key)
    _put(db_conn, team, {**SHOWN, **CREDENTIALS}, stored)
    services.save_integration(
        db_conn,
        workspace_id=team["workspace_id"],
        user_id=team["admin"],
        port="analytics_source",
        plugin="gsc",
        settings={**SHOWN, "client_secret": "VALUE-sent"},
        secrets={"client_secret": "VALUE-sent-as-secret"},
    )
    row = _stored(db_conn, team["workspace_id"])
    assert "VALUE" not in json.dumps(row["settings"])
    assert decrypt_secrets(row["secrets"], key) == {
        **CREDENTIALS,
        "refresh_token": "VALUE-newer",
        "client_secret": "VALUE-sent-as-secret",
    }


@pytest.mark.parametrize("plugin", ["gsc", "removed-plugin"])
def test_another_plugin_takes_over_no_credential(
    team: dict[str, Any], db_conn: psycopg.Connection[Any], key: str, plugin: str
) -> None:
    ws = team["workspace_id"]
    _put(db_conn, team, {**SHOWN, **CREDENTIALS})
    db_conn.execute(
        "UPDATE workspace_integrations SET plugin = %s WHERE workspace_id = %s", (plugin, ws)
    )
    [app] = services.list_integrations(db_conn, workspace_id=ws, user_id=team["viewer"])
    assert "VALUE" not in json.dumps(app["settings"])
    services.save_integration(
        db_conn,
        workspace_id=ws,
        user_id=team["admin"],
        port="analytics_source",
        plugin="fake",
        settings={},
        secrets={},
    )
    row = _stored(db_conn, ws)
    assert "VALUE" not in json.dumps(row["settings"])
    assert row["secrets"] is None
    events = db.list_events(db_conn, workspace_id=ws, event_type="settings.changed")
    assert "VALUE" not in json.dumps([e["payload"] for e in events])


@pytest.mark.parametrize(
    ("sent", "field"),
    [
        ({"service_account_json": {"private_key": "VALUE-three"}}, "service_account_json"),
        ({"refreshtoken": "VALUE-two"}, "refreshtoken"),
    ],
)
def test_refused_settings_are_named_without_their_values(
    team: dict[str, Any],
    db_conn: psycopg.Connection[Any],
    key: str,
    sent: dict[str, Any],
    field: str,
) -> None:
    with pytest.raises(ValueError, match=field) as refused:
        services.save_integration(
            db_conn,
            workspace_id=team["workspace_id"],
            user_id=team["admin"],
            port="analytics_source",
            plugin="gsc",
            settings={**SHOWN, **sent},
            secrets={},
        )
    assert "VALUE" not in str(refused.value)


def test_token_exchange_sends_the_stored_credentials(
    team: dict[str, Any],
    db_conn: psycopg.Connection[Any],
    monkeypatch: pytest.MonkeyPatch,
    key: str,
) -> None:
    ws = team["workspace_id"]
    login = {"client_secret": "VALUE-one", "refresh_token": "VALUE-two"}
    services.save_integration(
        db_conn,
        workspace_id=ws,
        user_id=team["admin"],
        port="analytics_source",
        plugin="gsc",
        settings=SHOWN,
        secrets=login,
    )
    forms: list[bytes] = []

    def _google(method: str, url: str, **kwargs: Any) -> SafeResponse:
        forms.append(kwargs.get("data") or b"")
        return SafeResponse(status_code=200, headers={}, content=b'{"access_token": "t"}')

    monkeypatch.setattr("engine.safe_http.safe_request", _google)
    tested = services.test_integration(
        db_conn, workspace_id=ws, user_id=team["admin"], port="analytics_source"
    )
    assert tested["ok"] is True
    assert b"client_secret=VALUE-one&refresh_token=VALUE-two" in forms[0]
    source = GSCAnalyticsSource.from_workspace_integration(db_conn, workspace_id=ws)
    assert source.is_configured() is True
    assert "VALUE" not in repr(source.settings)


def test_encrypt_credentials_moves_values_once(
    team: dict[str, Any],
    db_conn: psycopg.Connection[Any],
    capsys: pytest.CaptureFixture[str],
    cli_key: str,
) -> None:
    ws = team["workspace_id"]
    stored = encrypt_secrets({"refresh_token": "VALUE-newer"}, cli_key)
    _put(db_conn, team, {**SHOWN, **CREDENTIALS}, stored)
    before = _stored(db_conn, ws)

    assert _command(["encrypt-credentials", "--check"]) == 1
    assert _stored(db_conn, ws) == before
    assert _command(["encrypt-credentials"]) == 0
    after = _stored(db_conn, ws)
    assert after["settings"] == SHOWN
    assert decrypt_secrets(after["secrets"], cli_key) == {
        **CREDENTIALS,
        "refresh_token": "VALUE-newer",
    }
    assert _command(["encrypt-credentials"]) == 0
    assert _stored(db_conn, ws) == after
    assert _command(["encrypt-credentials", "--check"]) == 0

    out = capsys.readouterr()
    fields = "client_secret, refresh_token, service_account_json"
    line = f"{ws} analytics_source gsc: {fields}"
    assert out.out.splitlines() == [
        line,
        "1 app(s) to encrypt, 0 failed",
        line,
        "1 app(s) encrypted, 0 failed",
        "0 app(s) encrypted, 0 failed",
        "0 app(s) to encrypt, 0 failed",
    ]
    assert "VALUE" not in out.out + out.err


def test_encrypt_credentials_reads_the_pocket_key_file(
    team: dict[str, Any],
    db_conn: psycopg.Connection[Any],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    cli_key: str,
) -> None:
    _put(db_conn, team, {**SHOWN, **CREDENTIALS})
    (tmp_path / ".macy_secrets.json").write_text(json.dumps({"APP_ENCRYPTION_KEY": cli_key}))
    monkeypatch.setenv("POCKET_MODE", "true")
    monkeypatch.setenv("MACY_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("APP_ENCRYPTION_KEY", "")
    assert _command(["encrypt-credentials"]) == 0
    row = _stored(db_conn, team["workspace_id"])
    assert decrypt_secrets(row["secrets"], cli_key) == CREDENTIALS


def test_encrypt_credentials_reports_a_row_it_cannot_change(
    team: dict[str, Any],
    db_conn: psycopg.Connection[Any],
    capsys: pytest.CaptureFixture[str],
    cli_key: str,
) -> None:
    other = services.create_workspace(db_conn, slug=f"cred-{uuid.uuid4().hex[:8]}", name="Other")
    good = {"workspace_id": other["workspace_id"], "admin": team["admin"]}
    foreign = encrypt_secrets({"refresh_token": "VALUE-old"}, Fernet.generate_key().decode())
    _put(db_conn, team, {**SHOWN, **CREDENTIALS}, foreign)
    _put(db_conn, good, {**SHOWN, **CREDENTIALS})
    db_conn.execute(
        "INSERT INTO workspace_integrations (workspace_id, port, plugin, settings, updated_by) "
        "VALUES (%s, 'publisher', 'gone', %s, %s)",
        (good["workspace_id"], Jsonb({"url": "VALUE-url"}), team["admin"]),
    )
    before = _stored(db_conn, team["workspace_id"])

    assert _command(["encrypt-credentials"]) == 1
    out = capsys.readouterr().out
    assert f"{team['workspace_id']} analytics_source gsc: FAILED (InvalidToken)" in out
    assert f"{good['workspace_id']} publisher gone: FAILED (" in out
    assert "1 app(s) encrypted, 2 failed" in out
    assert "VALUE" not in out
    assert _stored(db_conn, team["workspace_id"]) == before
    assert (
        decrypt_secrets(_stored(db_conn, good["workspace_id"])["secrets"], cli_key) == CREDENTIALS
    )


def test_credential_fields_of_all_plugins_are_secrets() -> None:
    words = ("api_key", "credential", "password", "private", "secret", "service_account", "token")
    plain = {
        f"{plugin['plugin']}.{field['name']}"
        for plugins in services.list_port_plugins().values()
        for plugin in plugins
        for field in plugin["fields"]
        if not field["is_secret"]
        and field["field_type"] not in ("integer", "number", "boolean")
        and any(word in field["name"] for word in words)
    }
    assert plain == set()
