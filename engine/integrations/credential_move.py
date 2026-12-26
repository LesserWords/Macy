"""Move plugin credentials from `settings` to the encrypted `secrets` column (ADR-008)."""

import uuid
from typing import Any

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from engine import db, events
from engine.integrations.config import _resolve_keys, decrypt_secrets, encrypt_secrets
from engine.integrations.credentials import (
    InvalidSettings,
    secret_fields,
    split_credentials,
    untyped_credentials,
    validate_settings,
)
from engine.integrations.registry import get_plugin
from engine.safe_http import visible_setting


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
            plugin_cls = get_plugin(key[1], row["plugin"])
            settings_cls = plugin_cls.Settings
            unknown = sorted(row["settings"].keys() - settings_cls.model_fields.keys())
            if unknown:
                raise InvalidSettings(f"Unknown settings: {', '.join(unknown)}")
            untyped = split_credentials(row["settings"], untyped_credentials(plugin_cls))[1]
            if untyped:
                names = ", ".join(sorted(untyped))
                raise InvalidSettings(f"Credentials not typed as SecretStr: {names}")
            addresses = sorted(k for k, v in row["settings"].items() if visible_setting(v) != v)
            if addresses:
                names = ", ".join(addresses)
                raise InvalidSettings(f"User name or password in an address: {names}")
            shown, credentials = split_credentials(row["settings"], secret_fields(settings_cls))
            if credentials and not check:
                keys = _resolve_keys(None)
                stored = decrypt_secrets(row["secrets"], keys) if row["secrets"] is not None else {}
                # A value in `secrets` wins, as it does when the plugin reads its settings.
                merged = {**credentials, **stored}
                validate_settings(settings_cls, {**shown, **merged})
                cur.execute(
                    "UPDATE workspace_integrations SET settings = %s, secrets = %s "
                    "WHERE workspace_id = %s AND port = %s",
                    (Jsonb(shown), encrypt_secrets(merged, keys[0]), *key),
                )
                workspace_id, port = key
                events.emit(
                    conn,
                    workspace_id=workspace_id,
                    event_type="integration.credentials_encrypted",
                    entity_type="integration",
                    entity_id=uuid.uuid5(workspace_id, f"integration:{port}"),
                    payload={"port": port, "plugin": row["plugin"], "fields": sorted(credentials)},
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
                error = str(exc) if isinstance(exc, InvalidSettings) else type(exc).__name__
            if fields or error:
                row = {"workspace_id": str(workspace_id), "port": port, "plugin": plugin}
                results.append({**row, "fields": fields, "error": error})
    return results
