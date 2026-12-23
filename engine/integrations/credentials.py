"""Keep plugin credentials in the encrypted `secrets` column (ADR-008)."""

import uuid
from typing import Any, get_args

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from pydantic import BaseModel, SecretStr

from engine import db
from engine.integrations.config import _resolve_keys, decrypt_secrets, encrypt_secrets
from engine.integrations.registry import discover_plugins, get_plugin


def secret_fields(settings_cls: type[BaseModel]) -> set[str]:
    """Names of the settings that a plugin types as `SecretStr`."""
    return {
        name
        for name, field in settings_cls.model_fields.items()
        if field.annotation is SecretStr or SecretStr in get_args(field.annotation)
    }


def split_credentials(
    settings: dict[str, Any], names: set[str]
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Split settings into those to show and the credentials among them that have a value."""
    shown = {key: value for key, value in settings.items() if key not in names}
    return shown, {key: value for key, value in settings.items() if key in names and value}


def split_row(row: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    """The row without credentials in `settings`, and those credentials.

    Without the plugin, nobody can tell which settings are credentials, so none are shown.
    """
    plugin_cls = discover_plugins(row["port"]).get(row["port"], {}).get(row["plugin"])
    if plugin_cls is None:
        return {**row, "settings": {}}, {}
    names = secret_fields(plugin_cls.Settings)
    shown, credentials = split_credentials(dict(row.get("settings") or {}), names)
    return {**row, "settings": shown}, credentials


def _encrypt_row(
    conn: psycopg.Connection[Any], key: tuple[uuid.UUID, str], *, check: bool
) -> list[str]:
    credentials: dict[str, Any] = {}
    with conn.transaction(), conn.cursor(row_factory=dict_row) as cur:
        rows = cur.execute(
            "SELECT plugin, settings, secrets FROM workspace_integrations "
            "WHERE workspace_id = %s AND port = %s FOR UPDATE",
            key,
        ).fetchall()
        for row in rows:  # one, or none if it was removed since the list was read
            names = secret_fields(get_plugin(key[1], row["plugin"]).Settings)
            shown, credentials = split_credentials(row["settings"], names)
            if credentials and not check:
                keys = _resolve_keys(None)
                stored = decrypt_secrets(row["secrets"], keys) if row["secrets"] is not None else {}
                # A value in `secrets` wins, as it does when the plugin reads its settings.
                cur.execute(
                    "UPDATE workspace_integrations SET settings = %s, secrets = %s "
                    "WHERE workspace_id = %s AND port = %s",
                    (Jsonb(shown), encrypt_secrets({**credentials, **stored}, keys[0]), *key),
                )
    return sorted(credentials)


def encrypt_credentials(*, check: bool = False) -> list[dict[str, Any]]:
    """Move credentials from `settings` to `secrets`, one transaction per row.

    Returns the rows found or failed, with field names and error types only, never a value.
    `check` changes nothing. A second run finds nothing to move.
    """
    results: list[dict[str, Any]] = []
    with db.get_connection() as conn:
        rows = conn.execute(
            "SELECT workspace_id, port, plugin FROM workspace_integrations "
            "WHERE settings <> '{}' ORDER BY workspace_id, port"
        ).fetchall()
        for workspace_id, port, plugin in rows:
            fields: list[str] = []
            error: str | None = None
            try:
                fields = _encrypt_row(conn, (workspace_id, port), check=check)
            except Exception as exc:  # report the row and go on; the caller ends with an error
                error = type(exc).__name__
            if fields or error:
                row = {"workspace_id": str(workspace_id), "port": port, "plugin": plugin}
                results.append({**row, "fields": fields, "error": error})
    return results
