"""`macy rotate-key` covers every stored value under the instance key."""

from __future__ import annotations

import importlib
import json
import re
import threading
import time
import uuid
from collections.abc import Callable
from functools import partial
from pathlib import Path
from typing import Any

import psycopg
import pytest
from cryptography.fernet import Fernet
from pydantic import BaseModel, SecretStr
from standardwebhooks import Webhook

from engine import bootstrap, cli, db, events, observability, services
from engine.integrations.config import decrypt_secrets
from engine.safe_http import SafeResponse
from tests import test_m16_01_admin_api as admin_api

team = admin_api.team


@pytest.fixture
def keys(db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch) -> tuple[str, str]:
    """The command opens its own connection; other tests' rows must not be in its result."""
    monkeypatch.setenv("DATABASE_URL", _dsn(db_conn))
    monkeypatch.setattr("engine.safe_http.resolve_and_validate_host", lambda host: None)
    db_conn.execute("DELETE FROM workspace_integrations")
    db_conn.execute("DELETE FROM webhook_deliveries")
    db_conn.execute("DELETE FROM webhook_subscriptions")
    db_conn.commit()
    return _key(), _key()


ORDER_HINT = "Each value that a key opens already opens with the first key"


def _dsn(conn: psycopg.Connection[Any]) -> str:
    return f"{conn.info.dsn} password={conn.info.password}"


def _key() -> str:
    return Fernet.generate_key().decode()


def _webhook(ws: uuid.UUID, user: uuid.UUID, key: str) -> dict[str, Any]:
    return services.save_subscription(
        workspace_id=ws,
        user_id=user,
        url="https://receiver.example.com/in",
        event_types=["run.completed"],
        encryption_key=key,
    )


def _stored(conn: psycopg.Connection[Any], hook: dict[str, Any]) -> bytes:
    row = conn.execute(
        "SELECT secret FROM webhook_subscriptions WHERE id = %s", (hook["id"],)
    ).fetchone()
    assert row is not None
    return bytes(row[0])


def _app(ws: uuid.UUID, user: uuid.UUID, key: str | None, **secrets: str) -> None:
    services.save_integration(
        workspace_id=ws,
        user_id=user,
        port="news_search",
        plugin="brave",
        settings={},
        secrets=secrets,
        encryption_key=key,
    )


def _app_secret(conn: psycopg.Connection[Any], ws: uuid.UUID) -> bytes:
    row = conn.execute(
        "SELECT secrets FROM workspace_integrations WHERE workspace_id = %s", (ws,)
    ).fetchone()
    assert row is not None
    return bytes(row[0])


@pytest.fixture
def app_and_webhook(
    team: dict[str, Any], keys: tuple[str, str]
) -> tuple[uuid.UUID, dict[str, Any]]:
    """A workspace with an app and a webhook under the old key."""
    ws = team["workspace_id"]
    _app(ws, team["admin"], keys[0], api_key="app-secret-123")
    return ws, _webhook(ws, team["admin"], keys[0])


def _another_waits(conn: psycopg.Connection[Any]) -> bool:
    """Say if another connection waits for a lock within five seconds."""
    for _ in range(100):
        conn.execute("SELECT pg_stat_clear_snapshot()")
        row = conn.execute(
            "SELECT count(*) FROM pg_stat_activity "
            "WHERE datname = current_database() AND wait_event_type = 'Lock'"
        ).fetchone()
        if row is not None and row[0] >= 1:
            return True
        time.sleep(0.05)
    return False


def _paused(monkeypatch: pytest.MonkeyPatch, name: str) -> tuple[threading.Event, threading.Event]:
    """Stop a command at this function: one event says it is there, one lets it go on."""
    module, _, function = name.rpartition(".")
    real = getattr(importlib.import_module(module), function)
    read, go_on = threading.Event(), threading.Event()

    def _pause(*args: Any) -> Any:
        read.set()
        go_on.wait(20)
        return real(*args)

    monkeypatch.setattr(name, _pause)
    return read, go_on


def _rotate(old: str, new: str, *extra: str) -> int:
    """Run the command with the configured list `<new>,<old>`."""
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("APP_ENCRYPTION_KEY", f"{new},{old}")
        try:
            return cli.main(["rotate-key", *extra])
        except SystemExit as err:
            return int(err.code or 0)


def test_webhook_is_signed_with_its_secret_after_the_earlier_key_is_removed(
    team: dict[str, Any],
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    keys: tuple[str, str],
) -> None:
    old, new = keys
    ws = team["workspace_id"]
    hook = _webhook(ws, team["admin"], old)
    with db.get_connection() as conn:
        events.emit(
            conn,
            workspace_id=ws,
            event_type="run.completed",
            entity_type="run",
            entity_id=uuid.uuid4(),
            payload={},
        )
    assert _rotate(old, new) == 0
    out = capsys.readouterr()

    sent: list[dict[str, Any]] = []

    def _receive(method: str, url: str, **kwargs: Any) -> SafeResponse:
        sent.append(kwargs)
        return SafeResponse(status_code=200, headers={}, content=b"")

    monkeypatch.setattr("engine.safe_http.safe_request", _receive)
    services.deliver_webhooks(workspace_id=ws, encryption_key=new)
    assert len(sent) == 1
    [request] = sent
    Webhook(hook["secret"]).verify(request["data"], request["headers"])
    assert "Rotated 1 webhook secret(s)" in out.out
    assert "All stored values now open with the first key" in out.out
    assert "Check that the first key is the new key" in out.out
    assert "Remove only the keys after it" in out.out
    assert hook["secret"] not in out.out + out.err


def test_webhook_secret_that_no_key_opens_is_named_by_id(
    team: dict[str, Any],
    db_conn: psycopg.Connection[Any],
    capsys: pytest.CaptureFixture[str],
    keys: tuple[str, str],
) -> None:
    (old, new), other = keys, _key()
    good = _webhook(team["workspace_id"], team["admin"], old)
    foreign = _webhook(team["workspace_id"], team["admin"], other)
    before = _stored(db_conn, foreign)
    db_conn.commit()

    assert _rotate(old, new) == 1
    out = capsys.readouterr()
    assert f"Skipped: webhook {foreign['id']}" in out.err
    assert "1 webhook secret(s): no current key decrypts them" in out.err
    assert "Rotated 1 webhook secret(s)" in out.out
    assert _stored(db_conn, foreign) == before
    assert Fernet(new).decrypt(_stored(db_conn, good)).decode() == good["secret"]
    for hidden in (old, new, other, good["secret"], foreign["secret"]):
        assert hidden not in out.out + out.err


def test_rotation_of_one_workspace_keeps_the_others(
    team: dict[str, Any],
    db_conn: psycopg.Connection[Any],
    capsys: pytest.CaptureFixture[str],
    keys: tuple[str, str],
) -> None:
    old, new = keys
    other = services.create_workspace(db_conn, slug=f"rot-{uuid.uuid4().hex[:8]}", name="Other")
    db_conn.commit()
    hook = _webhook(team["workspace_id"], team["admin"], old)
    before = _stored(db_conn, hook)
    db_conn.commit()
    assert _rotate(old, new, "--workspace-id", str(other["workspace_id"])) == 0
    assert _stored(db_conn, hook) == before
    db_conn.commit()
    capsys.readouterr()
    assert _rotate(old, new, "--workspace-id", str(team["workspace_id"])) == 0
    assert "Remove only the keys after it" not in capsys.readouterr().out
    assert _stored(db_conn, hook) != before


def test_each_binary_column_is_reviewed_for_key_rotation(db_conn: psycopg.Connection[Any]) -> None:
    rows = db_conn.execute(
        "SELECT table_name || '.' || column_name FROM information_schema.columns "
        "WHERE table_schema = 'public' AND data_type = 'bytea'"
    ).fetchall()
    rotated = {"workspace_integrations.secrets", "webhook_subscriptions.secret"}
    not_encrypted = {"documents.content_hash"}
    assert {r[0] for r in rows} == rotated | not_encrypted


def test_each_module_that_encrypts_is_reviewed_for_key_rotation() -> None:
    """The column test sees only `bytea`: an encrypted value in a text column shows up here."""
    use = re.compile(r"\b(?:encrypt_secrets|_get_fernet_instance|(?:Multi)?Fernet)\(")
    engine = Path(cli.__file__).parent
    found = {
        path.relative_to(engine).as_posix()
        for path in engine.rglob("*.py")
        if use.search(path.read_text(encoding="utf-8"))
    }
    apps = {"integrations/config.py", "integrations/credential_move.py", "services.py"}
    assert found == apps | {"webhooks.py"}


def test_rotation_that_fails_changes_nothing(
    app_and_webhook: tuple[uuid.UUID, dict[str, Any]],
    db_conn: psycopg.Connection[Any],
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    keys: tuple[str, str],
) -> None:
    old, new = keys
    ws, hook = app_and_webhook
    before = _app_secret(db_conn, ws), _stored(db_conn, hook)
    monkeypatch.setattr("engine.integrations.config.LOCK_TIMEOUT", "300ms", raising=False)
    monkeypatch.setenv("DATABASE_URL", f"{_dsn(db_conn)} options='-c statement_timeout=2000'")
    with db_conn.transaction():
        db_conn.execute("SELECT 1 FROM webhook_subscriptions FOR UPDATE")
        assert _rotate(old, new) == 1
    out = capsys.readouterr()
    assert "Another change holds a stored secret" in out.err
    assert (_app_secret(db_conn, ws), _stored(db_conn, hook)) == before
    assert old not in out.out + out.err
    assert new not in out.out + out.err


def test_save_during_a_rotation_is_kept(
    team: dict[str, Any],
    db_conn: psycopg.Connection[Any],
    monkeypatch: pytest.MonkeyPatch,
    keys: tuple[str, str],
) -> None:
    old, new = keys
    ws = team["workspace_id"]
    _app(ws, team["admin"], old, api_key="first-secret")
    monkeypatch.setenv("APP_ENCRYPTION_KEY", f"{new},{old}")
    read, go_on = _paused(monkeypatch, "engine.integrations.config.rotate_secrets")
    rotation = threading.Thread(target=cli.main, args=(["rotate-key"],))
    save = threading.Thread(
        target=_app, args=(ws, team["admin"], None), kwargs={"api_key": "second-secret"}
    )
    rotation.start()
    has_read = read.wait(20)
    save.start()
    waits = _another_waits(db_conn)  # the rotation has read the row and has not written it yet
    go_on.set()
    rotation.join(20)
    save.join(20)
    assert has_read
    assert waits
    assert decrypt_secrets(_app_secret(db_conn, ws), [new]) == {"api_key": "second-secret"}


@pytest.mark.parametrize("pocket", [True, False])
def test_rotation_uses_the_configured_key_list(  # noqa: PLR0913
    pocket: bool,
    app_and_webhook: tuple[uuid.UUID, dict[str, Any]],
    db_conn: psycopg.Connection[Any],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    keys: tuple[str, str],
) -> None:
    old, new = keys
    ws, hook = app_and_webhook
    monkeypatch.setenv("APP_ENCRYPTION_KEY", "" if pocket else f"{new},{old}")
    monkeypatch.setenv("POCKET_MODE", str(pocket))
    monkeypatch.setenv("MACY_DATA_DIR", str(tmp_path))
    key_file = tmp_path / ".macy_secrets.json"
    if pocket:
        key_file.write_text(json.dumps({"APP_ENCRYPTION_KEY": f"{new},{old}"}), encoding="utf-8")
    try:
        code: int | str | None = cli.main(["rotate-key"])
    except SystemExit as err:
        code = err.code
    assert code == 0
    assert decrypt_secrets(_app_secret(db_conn, ws), [new]) == {"api_key": "app-secret-123"}
    assert Fernet(new).decrypt(_stored(db_conn, hook)).decode() == hook["secret"]
    if pocket:
        stored = json.loads(key_file.read_text(encoding="utf-8"))
        assert stored == {"APP_ENCRYPTION_KEY": f"{new},{old}"}


@pytest.mark.parametrize("configured", ["{0}", "{0},", "{0},{0}", ""])
def test_rotation_needs_two_configured_keys(
    configured: str,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    keys: tuple[str, str],
) -> None:
    monkeypatch.setenv("APP_ENCRYPTION_KEY", configured.format(keys[0]))
    try:
        code: int | str | None = cli.main(["rotate-key"])
    except SystemExit as err:
        code = err.code
    assert code == 1
    assert "configure two keys first" in capsys.readouterr().err


def test_rotation_without_a_stored_value_does_not_say_that_all_values_open(
    capsys: pytest.CaptureFixture[str], keys: tuple[str, str]
) -> None:
    assert _rotate(*keys) == 0
    out = capsys.readouterr().out
    assert "Rotated 0 integration secret(s)" in out
    assert "Rotated 0 webhook secret(s)" in out
    assert "All stored values now open" not in out
    assert "Remove only the keys after it" not in out


@pytest.mark.parametrize("stored", ["app", "webhook"])
def test_rotation_with_the_new_key_in_the_wrong_place_is_an_error(
    stored: str,
    team: dict[str, Any],
    capsys: pytest.CaptureFixture[str],
    keys: tuple[str, str],
) -> None:
    old, new = keys
    if stored == "app":
        _app(team["workspace_id"], team["admin"], old, api_key="app-secret-123")
    else:
        _webhook(team["workspace_id"], team["admin"], old)
    assert _rotate(new, old) == 1  # the list is "<old>,<new>"
    assert ORDER_HINT in capsys.readouterr().err
    _webhook(team["workspace_id"], team["admin"], _key())  # no key of the list opens this one
    assert _rotate(new, old) == 1
    out = capsys.readouterr()
    assert ORDER_HINT in out.err
    assert "Skipped: webhook" in out.err
    assert _rotate(old, new) == 1
    out = capsys.readouterr()
    assert ORDER_HINT not in out.err
    assert "Remove only the keys after it" not in out.out


def test_interrupted_rotation_ends_without_an_error_report(
    team: dict[str, Any],
    db_conn: psycopg.Connection[Any],
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    keys: tuple[str, str],
) -> None:
    old, new = keys
    ws = team["workspace_id"]
    _app(ws, team["admin"], old, api_key="app-secret-123")
    before = _app_secret(db_conn, ws)
    db_conn.commit()
    reports: list[str] = []
    monkeypatch.setattr(
        "engine.observability.ensure_sentry_initialized", lambda: reports.append("on")
    )

    def _interrupt(*_args: Any) -> bytes:
        raise KeyboardInterrupt

    monkeypatch.setattr("engine.integrations.config.rotate_secrets", _interrupt)
    code = 0
    try:
        code = _rotate(old, new)
    except KeyboardInterrupt:
        code = -1
    out = capsys.readouterr()
    assert code == 130
    assert reports == []
    assert _app_secret(db_conn, ws) == before
    assert old not in out.out + out.err
    assert new not in out.out + out.err


def test_key_as_an_argument_is_refused_and_not_shown(
    capsys: pytest.CaptureFixture[str], keys: tuple[str, str]
) -> None:
    old, new = keys
    for extra in ((f"--current-keys={old}", new), (new,), ("--new-key", new)):
        assert _rotate(old, new, *extra) == 2
        out = capsys.readouterr()
        assert "rotate-key takes only --workspace-id" in out.err
        assert old not in out.out + out.err
        assert new not in out.out + out.err


def test_error_report_shows_no_instance_key(keys: tuple[str, str]) -> None:
    old, new = keys
    scrubbed = observability.scrub_sensitive_data(
        {
            "extra": {
                "current_keys": ["short-old", "short-older"],
                "new_key": "short-new",
                "encryption_key": "short-key",
                "argv": [f"--current-keys={old},{new}", f"x{old}", f"\\n{new.replace('=', '%3D')}"],
                "new_keyword": "optics",
                "content_hash": "a" * 64,
            }
        }
    )
    assert scrubbed is not None
    text = json.dumps(scrubbed)
    for hidden in (old, new[:-1], "short-old", "short-new", "short-key"):
        assert hidden not in text
    assert "optics" in text
    assert "a" * 64 in text


def test_command_in_pocket_mode_uses_the_stored_key(
    team: dict[str, Any],
    db_conn: psycopg.Connection[Any],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    keys: tuple[str, str],
) -> None:
    ws = team["workspace_id"]
    monkeypatch.setenv("APP_ENCRYPTION_KEY", "")
    monkeypatch.setenv("POCKET_MODE", "true")
    monkeypatch.setenv("MACY_DATA_DIR", str(tmp_path))
    stored = json.dumps({"APP_ENCRYPTION_KEY": keys[0]})
    (tmp_path / ".macy_secrets.json").write_text(stored, encoding="utf-8")
    command = ["integrations", "set", "--port", "news_search", "--plugin", "brave"]
    command += ["--workspace-id", str(ws), "--user-id", str(team["admin"])]
    assert cli.main([*command, "--secrets", '{"api_key": "app-secret-123"}']) == 0
    assert decrypt_secrets(_app_secret(db_conn, ws), [keys[0]]) == {"api_key": "app-secret-123"}


def _pocket_without_key(monkeypatch: pytest.MonkeyPatch, data_dir: Path) -> Path:
    monkeypatch.setenv("APP_ENCRYPTION_KEY", "")
    monkeypatch.setenv("POCKET_MODE", "true")
    monkeypatch.setenv("MACY_DATA_DIR", str(data_dir))
    return data_dir / ".macy_secrets.json"


@pytest.mark.parametrize("without_database", ["", "1"])
def test_command_in_pocket_mode_without_the_key_file_creates_no_key(
    without_database: str,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
) -> None:
    key_file = _pocket_without_key(monkeypatch, tmp_path / "data")
    for name in ("MACY_STATELESS", "MACY_MCP_STANDALONE"):  # only for commands with that option
        monkeypatch.setenv(name, without_database)
    for command in (["crontab"], ["rotate-key"], ["encrypt-credentials", "--check"]):
        assert cli.main(command) == 1
        assert f"No instance key in {key_file}" in capsys.readouterr().err
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize(
    "command",
    [
        "plugins list",
        "capabilities list",
        "integrations preset list",
        "verify-sources --offline",
        "test-sentry",
        "audit https://example.com/",
        "audit https://example.com/ --stateless",
        "import-draft --file draft.md --stateless",
        "adapt-draft --file draft.md --stateless --offline --industry-pack general",
    ],
)
def test_command_without_the_database_needs_no_key(
    command: str,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
) -> None:
    draft = tmp_path / "draft.md"
    draft.write_text("# Lens guide\n\nChoose a lens for each use.\n", encoding="utf-8")
    data_dir = tmp_path / "data"
    _pocket_without_key(monkeypatch, data_dir)
    report = {"url": "https://example.com/", "overall_score": 90, "grade": "A"}
    monkeypatch.setattr("engine.services.run_url_audit", lambda **_kwargs: report)
    monkeypatch.setattr("engine.observability.send_test_sentry_event", lambda: "event-1")
    assert cli.main([str(draft) if a == "draft.md" else a for a in command.split()]) == 0
    assert "instance key" not in capsys.readouterr().err
    assert not data_dir.exists()


DAMAGE = {
    "json": b'{"APP_ENCRYPTION_KEY": "hidden-value',
    "bytes": b'{"APP_ENCRYPTION_KEY": "hidden-value\xff"}',
    "access": b'{"APP_ENCRYPTION_KEY": "hidden-value"}',
    "empty": b"",
    "list": b"[]",
    "text": b'"hidden-value"',
    "no key": b'{"OTHER": "hidden-value"}',
    "blank key": b'{"APP_ENCRYPTION_KEY": " "}',
    "null key": b'{"APP_ENCRYPTION_KEY": null}',
}


def _damage(key_file: Path, damage: str, monkeypatch: pytest.MonkeyPatch) -> None:
    """Leave a key file that Macy cannot use."""
    key_file.write_bytes(DAMAGE[damage])
    if damage == "access":
        read_text = Path.read_text

        def _refuse(path: Path, *args: Any, **kwargs: Any) -> str:
            if path == key_file:
                raise PermissionError(13, "Permission denied")
            return read_text(path, *args, **kwargs)

        monkeypatch.setattr(Path, "read_text", _refuse)


@pytest.mark.parametrize("damage", DAMAGE)
def test_damaged_key_file_is_named_with_the_way_back(
    damage: str,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
) -> None:
    key_file = _pocket_without_key(monkeypatch, tmp_path)
    _damage(key_file, damage, monkeypatch)
    before = key_file.read_bytes()
    messages = [_refusal(partial(bootstrap.ensure_pocket_secrets, data_dir=tmp_path))]
    for command in (["crontab"], ["encrypt-credentials"]):
        assert cli.main(command) == 1
        messages.append(capsys.readouterr().err)
    for message in messages:
        assert f"Cannot read the key file {key_file}" in message
        assert '"Restore the key file" in docs/runbook.md' in message
        assert "hidden-value" not in message
    assert key_file.read_bytes() == before


@pytest.mark.parametrize("damage", ["json", "bytes", "access"])
def test_key_in_the_environment_needs_no_key_file(
    damage: str,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
    keys: tuple[str, str],
) -> None:
    key_file = _pocket_without_key(monkeypatch, tmp_path)
    monkeypatch.setenv("APP_ENCRYPTION_KEY", keys[0])
    _damage(key_file, damage, monkeypatch)
    before = key_file.read_bytes()
    code = -1
    try:
        code = cli.main(["crontab"])
    except ValueError:
        code = -2
    assert (code, capsys.readouterr().err) == (0, "")
    assert key_file.read_bytes() == before


def test_rotation_without_a_database_says_to_check_the_database(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], keys: tuple[str, str]
) -> None:
    url = "postgres://app:hidden-value@127.0.0.1:1/macy?connect_timeout=2"
    monkeypatch.setenv("DATABASE_URL", url)
    assert _rotate(*keys) == 1
    err = capsys.readouterr().err
    assert "the rotation did not complete" in err
    assert "Check the database" in err
    assert "Check the keys" not in err
    assert "hidden-value" not in err
    assert "127.0.0.1" not in err


@pytest.mark.parametrize("wrong", ["key", "workspace"])
def test_wrong_value_shows_no_key(
    wrong: str,
    team: dict[str, Any],
    capsys: pytest.CaptureFixture[str],
    keys: tuple[str, str],
) -> None:
    old, new = keys
    _app(team["workspace_id"], team["admin"], old, api_key="app-secret-123")
    extra = ("--workspace-id", "not-an-id") if wrong == "workspace" else ()
    assert _rotate("short-key-value" if wrong == "key" else old, new, *extra) == 1
    out = capsys.readouterr()
    assert "the rotation did not complete" in out.err
    for hidden in (old, new, "short-key-value"):
        assert hidden not in out.out + out.err


def _refusal(save: Callable[[], object]) -> str:
    try:
        save()
    except Exception as err:
        return str(err)
    return ""


def test_app_with_an_unreadable_secret_takes_new_secrets(
    team: dict[str, Any], db_conn: psycopg.Connection[Any], keys: tuple[str, str]
) -> None:
    lost, new = keys
    ws = team["workspace_id"]
    _app(ws, team["admin"], lost, api_key="first-secret")
    before = _app_secret(db_conn, ws)
    db_conn.commit()
    for without in ({}, {"api_key": ""}, {"api_key": "  "}, {"count": "5"}):
        refused = _refusal(partial(_app, ws, team["admin"], new, **without))
        assert "Enter all secrets of this app again: api_key" in refused
        assert _app_secret(db_conn, ws) == before
        db_conn.commit()
    _app(ws, team["admin"], new, api_key="second-secret")
    assert decrypt_secrets(_app_secret(db_conn, ws), [new]) == {"api_key": "second-secret"}


class _TwoSecrets:
    class Settings(BaseModel):
        api_login: SecretStr | None = None
        api_password: SecretStr | None = None


@pytest.fixture
def save_unreadable(
    team: dict[str, Any], monkeypatch: pytest.MonkeyPatch, keys: tuple[str, str]
) -> Callable[..., Any]:
    """Save again an app with two secrets whose key is lost."""
    monkeypatch.setattr("engine.services.get_plugin", lambda _port, _plugin: _TwoSecrets)
    lost = {"api_login": "first-login", "api_password": "first-word"}
    _app(team["workspace_id"], team["admin"], keys[0], **lost)
    return partial(
        services.save_integration,
        workspace_id=team["workspace_id"],
        user_id=team["admin"],
        port="news_search",
        plugin="brave",
        encryption_key=keys[1],
    )


def test_unreadable_app_with_two_secrets_needs_both(
    save_unreadable: Callable[..., Any],
    team: dict[str, Any],
    db_conn: psycopg.Connection[Any],
    keys: tuple[str, str],
) -> None:
    ws = team["workspace_id"]
    before = _app_secret(db_conn, ws)
    db_conn.commit()
    both = {"api_login": "second-login", "api_password": "second-word"}
    one = {"api_login": both["api_login"]}
    refused = _refusal(partial(save_unreadable, settings={}, secrets=one))
    assert "Enter all secrets of this app again: api_login, api_password" in refused
    assert _app_secret(db_conn, ws) == before
    db_conn.commit()
    save_unreadable(settings={}, secrets=both)
    assert decrypt_secrets(_app_secret(db_conn, ws), [keys[1]]) == both


def test_preset_writes_its_apps_in_the_order_of_the_rotation(team: dict[str, Any]) -> None:
    applied = services.apply_integration_preset(
        workspace_id=team["workspace_id"],
        user_id=team["admin"],
        preset_name="pocket_free",
        encryption_key=_key(),
    )
    ports = [row["port"] for row in applied]
    assert len(ports) == 5
    assert ports == sorted(ports)


def test_removal_of_apps_takes_its_locks_in_the_order_of_the_rotation(
    team: dict[str, Any], db_conn: psycopg.Connection[Any], keys: tuple[str, str]
) -> None:
    ws = team["workspace_id"]
    applied = services.apply_integration_preset(
        workspace_id=ws, user_id=team["admin"], preset_name="pocket_free", encryption_key=keys[0]
    )
    ports = sorted(row["port"] for row in applied)
    lock = (
        "SELECT port FROM workspace_integrations WHERE workspace_id = %s AND port = %s "
        "FOR NO KEY UPDATE SKIP LOCKED"
    )

    def _remove() -> None:
        with db.get_connection() as conn, conn.transaction():
            db.delete_workspace_integrations(conn, workspace_id=ws, ports=ports[::-1])

    removal = threading.Thread(target=_remove)
    with db_conn.transaction():
        db_conn.execute(lock, (ws, ports[0]))
        removal.start()
        waits = _another_waits(db_conn)
        last = db_conn.execute(lock, (ws, ports[-1])).fetchone()
    removal.join(20)
    assert waits
    assert last == (ports[-1],)  # the removal waits for the first app and holds no other
    left = db_conn.execute(
        "SELECT count(*) FROM workspace_integrations WHERE workspace_id = %s", (ws,)
    ).fetchone()
    assert left == (0,)


@pytest.mark.parametrize(
    ("first", "second", "pause_at"),
    [
        ("rotate-key", "encrypt-credentials", "engine.integrations.config.rotate_secrets"),
        (
            "encrypt-credentials",
            "rotate-key",
            "engine.integrations.credential_move.encrypt_secrets",
        ),
    ],
)
def test_move_of_credentials_during_a_rotation_loses_no_value(  # noqa: PLR0913
    first: str,
    second: str,
    pause_at: str,
    team: dict[str, Any],
    db_conn: psycopg.Connection[Any],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    keys: tuple[str, str],
) -> None:
    old, new = keys
    ws = team["workspace_id"]
    for module in ("services", "integrations.credential_move"):
        monkeypatch.setattr(f"engine.{module}.get_plugin", lambda _port, _plugin: _TwoSecrets)
    both = {"api_login": "login-1", "api_password": "stored-word"}
    _app(ws, team["admin"], old, **{"api_password": both["api_password"]})
    db_conn.execute("""UPDATE workspace_integrations SET settings = '{"api_login": "login-1"}'""")
    db_conn.commit()
    monkeypatch.setenv("APP_ENCRYPTION_KEY", f"{new},{old}")
    read, go_on = _paused(monkeypatch, pause_at)
    codes: dict[str, int] = {}
    commands = [
        threading.Thread(target=lambda name=name: codes.update({name: cli.main([name])}))
        for name in (first, second)
    ]
    commands[0].start()
    has_read = read.wait(20)
    commands[1].start()
    waits = _another_waits(db_conn)
    go_on.set()
    for command in commands:
        command.join(20)
    assert has_read
    assert waits
    assert codes["encrypt-credentials"] == 0
    assert decrypt_secrets(_app_secret(db_conn, ws), [new]) == both
    out = capsys.readouterr()
    for hidden in (old, new, *both.values()):
        assert hidden not in out.out + out.err


def test_move_of_credentials_with_a_wrong_key_shows_no_key(
    team: dict[str, Any],
    db_conn: psycopg.Connection[Any],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    keys: tuple[str, str],
) -> None:
    ws = team["workspace_id"]
    _app(ws, team["admin"], keys[0], api_key="stored-secret")
    before = _app_secret(db_conn, ws)
    db_conn.execute("""UPDATE workspace_integrations SET settings = '{"api_key": "plain-1"}'""")
    db_conn.commit()
    monkeypatch.setenv("APP_ENCRYPTION_KEY", f"short-key-value,{keys[0]}")
    assert cli.main(["encrypt-credentials"]) == 1
    out = capsys.readouterr()
    assert "FAILED (ValueError)" in out.out
    for hidden in (keys[0], "short-key-value", "stored-secret", "plain-1"):
        assert hidden not in out.out + out.err
    assert _app_secret(db_conn, ws) == before


@pytest.mark.parametrize(
    ("settings", "secrets", "stored"),
    [
        ({"api_login": "login-2", "api_password": "word-2"}, {}, ["login-2", "word-2"]),
        ({"api_login": "login-2"}, {"api_password": "word-2"}, ["login-2", "word-2"]),
        ({}, {"api_login": "login-2", "api_password": None}, ["login-2"]),
    ],
)
def test_unreadable_app_takes_each_form_of_a_new_secret(  # noqa: PLR0913
    settings: dict[str, Any],
    secrets: dict[str, Any],
    stored: list[str],
    save_unreadable: Callable[..., Any],
    team: dict[str, Any],
    db_conn: psycopg.Connection[Any],
    keys: tuple[str, str],
) -> None:
    assert _refusal(partial(save_unreadable, settings=settings, secrets=secrets)) == ""
    saved = decrypt_secrets(_app_secret(db_conn, team["workspace_id"]), [keys[1]])
    assert list(saved.values()) == stored
