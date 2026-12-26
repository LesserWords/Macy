"""Tests for M7-02 D1 zero-.env secret bootstrap and Python SQL migration runner."""

from __future__ import annotations

import json
import os
from pathlib import Path

import psycopg
import pytest
from cryptography.fernet import Fernet
from psycopg import sql


def test_ensure_pocket_secrets_generates_persists_and_reuses_keys(tmp_path: Path) -> None:
    """D1: Pocket mode generates valid persistent keys once and reuses them across boots."""
    from engine.bootstrap import SECRETS_FILENAME, ensure_pocket_secrets

    env: dict[str, str] = {"POCKET_MODE": "true"}
    first = ensure_pocket_secrets(data_dir=tmp_path, env=env)

    secrets_file = tmp_path / SECRETS_FILENAME
    assert secrets_file.is_file()
    Fernet(first["APP_ENCRYPTION_KEY"].encode("ascii"))
    assert env["APP_ENCRYPTION_KEY"] == first["APP_ENCRYPTION_KEY"]

    if os.name != "nt":
        assert (secrets_file.stat().st_mode & 0o777) == 0o600

    # Second boot with fresh env reloads exact same keys
    env_second: dict[str, str] = {"POCKET_MODE": "true"}
    second = ensure_pocket_secrets(data_dir=tmp_path, env=env_second)
    assert second == first
    assert env_second["APP_ENCRYPTION_KEY"] == first["APP_ENCRYPTION_KEY"]


def test_ensure_pocket_secrets_skips_when_non_pocket_or_preset(tmp_path: Path) -> None:
    """D1: Non-pocket mode never auto-generates secrets; explicit env vars win."""
    from engine.bootstrap import SECRETS_FILENAME, ensure_pocket_secrets

    non_pocket_env: dict[str, str] = {}
    assert ensure_pocket_secrets(data_dir=tmp_path, env=non_pocket_env) == {}
    assert not (tmp_path / SECRETS_FILENAME).exists()

    explicit_key = Fernet.generate_key().decode("ascii")
    env_preset: dict[str, str] = {
        "POCKET_MODE": "true",
        "APP_ENCRYPTION_KEY": explicit_key,
    }
    res = ensure_pocket_secrets(data_dir=tmp_path, env=env_preset)
    assert res["APP_ENCRYPTION_KEY"] == explicit_key
    persisted = json.loads((tmp_path / SECRETS_FILENAME).read_text(encoding="utf-8"))
    assert persisted["APP_ENCRYPTION_KEY"] == explicit_key

    # A file without a usable key stops Studio: a new key would not open the saved secrets.
    (tmp_path / SECRETS_FILENAME).write_text("[]", encoding="utf-8")
    message = ""
    try:
        ensure_pocket_secrets(data_dir=tmp_path, env={"POCKET_MODE": "true"})
    except RuntimeError as exc:
        message = str(exc)
    assert "Cannot read the key file" in message
    assert (tmp_path / SECRETS_FILENAME).read_text(encoding="utf-8") == "[]"


def test_python_migration_runner_applies_idempotently(tmp_path: Path) -> None:
    """D1: Python migration runner executes -- migrate:up blocks once and handles errors."""
    from engine.migrations import (
        apply_pending_migrations,
        parse_migration_up,
        run_startup_migrations,
    )

    owner_url = os.environ["OWNER_DATABASE_URL"]

    sql_sample = (
        "-- migrate:up\n"
        "CREATE TEMP TABLE m7_mig_test (id int);\n"
        "-- migrate:down\n"
        "DROP TABLE m7_mig_test;\n"
    )
    assert "CREATE TEMP TABLE" in parse_migration_up(sql_sample)
    assert "DROP TABLE" not in parse_migration_up(sql_sample)

    mig_dir = tmp_path / "migrations"
    mig_dir.mkdir()
    table_name = f"m7_mig_ok_{os.getpid()}"
    (mig_dir / "99990101000001_create_tmp.sql").write_text(
        f"-- migrate:up\nCREATE TEMP TABLE {table_name} (id int);\n"
        f"-- migrate:down\nDROP TABLE {table_name};\n",
        encoding="utf-8",
    )

    with psycopg.connect(owner_url, autocommit=True) as owner_conn:
        try:
            applied = apply_pending_migrations(owner_conn, migrations_dir=mig_dir)
            assert applied == ["99990101000001"]

            # Second run via run_startup_migrations is a no-op
            assert (
                run_startup_migrations(
                    env={"AUTO_MIGRATE": "true", "MIGRATION_DATABASE_URL": owner_url},
                    migrations_dir=mig_dir,
                )
                == []
            )
            assert run_startup_migrations(env={"AUTO_MIGRATE": "false"}) == []
            assert run_startup_migrations(env={"AUTO_MIGRATE": "true"}) == []

            # Failing migration rolls back cleanly and is not recorded
            (mig_dir / "99990101000002_bad.sql").write_text(
                "-- migrate:up\nSELECT * FROM nonexistent_table_xyz_123;\n",
                encoding="utf-8",
            )
            with pytest.raises(psycopg.Error):
                apply_pending_migrations(owner_conn, migrations_dir=mig_dir)
        finally:
            with owner_conn.cursor() as cur:
                cur.execute(
                    "DELETE FROM schema_migrations WHERE version IN (%s, %s)",
                    ("99990101000001", "99990101000002"),
                )
                cur.execute(sql.SQL("DROP TABLE IF EXISTS {}").format(sql.Identifier(table_name)))


def test_ensure_migrations_table_creates_when_missing() -> None:
    """D1: _ensure_migrations_table executes CREATE TABLE when to_regclass returns None."""
    from unittest.mock import MagicMock

    from engine.migrations import _ensure_migrations_table

    fake_conn = MagicMock()
    fake_cur = fake_conn.cursor.return_value.__enter__.return_value
    fake_cur.fetchone.return_value = (None,)
    _ensure_migrations_table(fake_conn)
    assert fake_cur.execute.call_count == 2


def _pocket_reader_env(monkeypatch: pytest.MonkeyPatch, data_dir: Path) -> None:
    """The env of a process beside Studio: Pocket mode, data volume, no key set."""
    monkeypatch.setenv("POCKET_MODE", "true")
    monkeypatch.setenv("MACY_DATA_DIR", str(data_dir))
    # Set, not deleted: monkeypatch then removes what the entry writes. Empty counts as unset.
    monkeypatch.setenv("APP_ENCRYPTION_KEY", "")


def test_worker_entry_decrypts_with_stored_key(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """#327: the worker entry loads the stored instance key before its loop."""
    from engine import __main__ as entry
    from engine.bootstrap import SECRETS_FILENAME
    from engine.integrations.config import decrypt_secrets, encrypt_secrets

    key = Fernet.generate_key().decode("ascii")
    (tmp_path / SECRETS_FILENAME).write_text(
        json.dumps({"APP_ENCRYPTION_KEY": key}), encoding="utf-8"
    )
    stored_value = encrypt_secrets({"token": "stored-value"}, key)
    _pocket_reader_env(monkeypatch, tmp_path)
    seen: list[dict[str, str]] = []

    def loop_reads_a_secret() -> None:
        seen.append(decrypt_secrets(stored_value, os.environ["APP_ENCRYPTION_KEY"]))

    monkeypatch.setattr(entry, "run_worker_loop", loop_reads_a_secret)
    try:
        entry.main(["--worker"])
    except Exception as exc:  # noqa: BLE001
        pytest.fail(f"worker loop could not decrypt: {type(exc).__name__}")

    assert seen == [{"token": "stored-value"}]


def test_worker_entry_missing_key_file_stops(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """#327: only the API app creates the key; the worker stops and says what to do."""
    from engine import __main__ as entry
    from engine.bootstrap import SECRETS_FILENAME

    _pocket_reader_env(monkeypatch, tmp_path)
    loops: list[bool] = []
    monkeypatch.setattr(entry, "run_worker_loop", lambda: loops.append(True))

    message = ""
    try:
        entry.main(["--worker"])
    except RuntimeError as exc:
        message = str(exc)

    assert str(tmp_path / SECRETS_FILENAME) in message
    assert "Start Studio first" in message
    assert loops == []
    assert list(tmp_path.iterdir()) == []


def test_worker_entry_uses_an_env_key_without_a_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """#327: a key set by the operator needs no key file, and the worker writes none."""
    from engine import __main__ as entry

    _pocket_reader_env(monkeypatch, tmp_path)
    key = Fernet.generate_key().decode("ascii")
    monkeypatch.setenv("APP_ENCRYPTION_KEY", key)
    loops: list[bool] = []
    monkeypatch.setattr(entry, "run_worker_loop", lambda: loops.append(True))

    assert entry.main(["--worker"]) == 0

    assert loops == [True]
    assert os.environ["APP_ENCRYPTION_KEY"] == key
    assert list(tmp_path.iterdir()) == []


MCP_HTTP = ["mcp", "--transport", "streamable-http"]


def _record_mcp_starts(monkeypatch: pytest.MonkeyPatch, stored_value: bytes = b"") -> list[object]:
    """Replace the two blocking servers; each start decrypts `stored_value` if there is one."""
    from engine.integrations.config import decrypt_secrets
    from engine.mcp import server as mcp_server

    starts: list[object] = []

    def start(_bundle: object, **_kwargs: object) -> None:
        key = os.environ["APP_ENCRYPTION_KEY"]
        starts.append(decrypt_secrets(stored_value, key) if stored_value else "started")

    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.setattr(mcp_server, "run_streamable_http_server", start)
    monkeypatch.setattr(mcp_server, "run_stdio_server", start)
    return starts


@pytest.mark.usefixtures("db_conn")
@pytest.mark.parametrize("args", [MCP_HTTP, ["mcp"]], ids=["http", "stdio"])
def test_mcp_entry_decrypts_with_stored_key(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, args: list[str]
) -> None:
    """#341: the mcp service reads the key that Studio stored before it serves a tool."""
    from engine import cli
    from engine.bootstrap import SECRETS_FILENAME
    from engine.integrations.config import encrypt_secrets

    key = Fernet.generate_key().decode("ascii")
    stored_file = tmp_path / SECRETS_FILENAME
    stored_file.write_text(json.dumps({"APP_ENCRYPTION_KEY": key}), encoding="utf-8")
    content = stored_file.read_bytes()
    _pocket_reader_env(monkeypatch, tmp_path)
    starts = _record_mcp_starts(monkeypatch, encrypt_secrets({"token": "stored-value"}, key))

    code = cli.main(args)

    assert (code, starts) == (0, [{"token": "stored-value"}])
    assert stored_file.read_bytes() == content


@pytest.mark.usefixtures("db_conn")
def test_mcp_entry_missing_key_file_stops(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """#341: the mcp service never creates the key; it stops and says what to do."""
    from engine import cli
    from engine.bootstrap import SECRETS_FILENAME

    _pocket_reader_env(monkeypatch, tmp_path)
    starts = _record_mcp_starts(monkeypatch)

    code = cli.main(MCP_HTTP)

    err = capsys.readouterr().err
    assert (code, starts) == (1, [])
    assert str(tmp_path / SECRETS_FILENAME) in err
    assert "Start Studio first" in err
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize(
    ("flags", "standalone"), [(["--stateless"], ""), (["--mock"], ""), ([], "1")]
)
def test_mcp_without_a_database_needs_no_key(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, flags: list[str], standalone: str
) -> None:
    """#341: stateless and demo MCP read no stored credential, so they start without a key."""
    from engine import cli

    _pocket_reader_env(monkeypatch, tmp_path)
    starts = _record_mcp_starts(monkeypatch)
    monkeypatch.setenv("MACY_MCP_STANDALONE", standalone)

    assert cli.main(["mcp", *flags]) == 0

    assert starts == ["started"]
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize(
    ("stack", "studio"), [("compose.team.yaml", "studio"), ("compose.pocket.yaml", "macy")]
)
def test_mcp_service_mounts_the_volume_with_the_key(stack: str, studio: str) -> None:
    """#341: mcp reads the same data volume as Studio and starts after Studio made the key."""
    import yaml

    path = Path(__file__).resolve().parent.parent / "infra" / stack
    services = yaml.safe_load(path.read_text(encoding="utf-8"))["services"]
    mcp = services["mcp"]

    def data_volume(service: dict[str, list[str]]) -> list[str]:
        return [v for v in service["volumes"] if v.endswith(":/data")]

    assert len(data_volume(mcp)) == 1
    assert data_volume(mcp) == data_volume(services[studio])
    assert mcp["environment"]["POCKET_MODE"] == "true"
    assert mcp["environment"]["MACY_DATA_DIR"] == "/data"
    assert mcp["depends_on"][studio] == {"condition": "service_healthy"}
