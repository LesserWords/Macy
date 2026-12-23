"""Integration configuration, secrets encryption with Fernet, and MultiFernet rotation (ADR-008)."""

import json
import os
import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

import psycopg
from cryptography.fernet import Fernet, InvalidToken, MultiFernet
from pydantic import BaseModel

from engine.integrations.credentials import (
    checked_secrets,
    secret_fields,
    split_credentials,
    validate_settings,
)
from engine.integrations.registry import IntegrationMisconfigured, IntegrationMissing, get_plugin


def _get_fernet_instance(keys: Sequence[str | bytes] | str | bytes) -> MultiFernet:
    key_list = [keys] if isinstance(keys, (str, bytes)) else list(keys)
    fernets = [Fernet(k.encode("utf-8") if isinstance(k, str) else k) for k in key_list]
    return MultiFernet(fernets)


def encrypt_secrets(secrets: dict[str, Any], key: str | bytes) -> bytes:
    """Encrypt secrets dictionary into bytes using Fernet."""
    f = Fernet(key.encode("utf-8") if isinstance(key, str) else key)
    payload = json.dumps(secrets).encode("utf-8")
    return f.encrypt(payload)


def decrypt_secrets(
    encrypted_secrets: bytes | memoryview,
    keys: Sequence[str | bytes] | str | bytes,
) -> dict[str, Any]:
    """Decrypt encrypted bytes into secrets dictionary using MultiFernet."""
    mf = _get_fernet_instance(keys)
    raw_bytes = bytes(encrypted_secrets)
    decrypted_bytes = mf.decrypt(raw_bytes)
    res: dict[str, Any] = json.loads(decrypted_bytes.decode("utf-8"))
    return res


def rotate_secrets(
    encrypted_secrets: bytes | memoryview,
    current_keys: Sequence[str | bytes],
    new_key: str | bytes,
) -> bytes:
    """Re-encrypt secrets under a new primary key using MultiFernet."""
    all_keys: list[str | bytes] = [new_key] + [k for k in current_keys if k != new_key]
    mf = _get_fernet_instance(all_keys)
    raw_bytes = bytes(encrypted_secrets)
    return mf.rotate(raw_bytes)


def _opens(value: bytes | memoryview, key: str) -> bool:
    try:
        Fernet(key).decrypt(bytes(value))
    except InvalidToken:
        return False
    return True


def mask_secrets(secrets: dict[str, Any]) -> dict[str, str]:
    """Return dictionary with all secret values masked."""
    return {k: "********" for k in secrets}


def _resolve_keys(key_arg: str | list[str] | None) -> list[str]:
    if key_arg is not None:
        return [key_arg] if isinstance(key_arg, str) else list(key_arg)
    env_key = os.environ.get("APP_ENCRYPTION_KEY")
    if not env_key:
        msg = "APP_ENCRYPTION_KEY environment variable is required to encrypt/decrypt secrets"
        raise ValueError(msg)
    return [k.strip() for k in env_key.split(",") if k.strip()]


# ADR-046: ports a workspace may take from a parent. `publisher` and `analytics_source`
# point at a brand's own CMS and data, so they stay per workspace (also a DB CHECK).
INHERITABLE_PORTS = ("extractor", "feed_source", "keyword_provider", "llm", "news_search")

_ROW_FIELDS = ("plugin", "settings", "secrets", "key_version", "updated_by", "updated_at")


def _side(row: dict[str, Any], prefix: str) -> dict[str, Any]:
    return {field: row[f"{prefix}_{field}"] for field in _ROW_FIELDS}


# ADR-046: the only settings a child may change while it uses the parent's key, keyed by
# (port, plugin). Only plugins that declare `reports_real_cost` (their usage_ledger rows
# carry each model's provider cost) may switch models; openai_compat and ollama charge a
# flat unit_cost_usd, so every field must match. `fake` is allowlisted for tests only.
CHILD_SETTINGS: dict[tuple[str, str], frozenset[str]] = {
    ("llm", "fake"): frozenset({"model_name", "models_by_stage"}),
    ("llm", "openrouter"): frozenset({"default_model", "models_by_stage"}),
}


def parent_key_allowed(port: str, plugin: str, own: dict[str, Any], parent: dict[str, Any]) -> bool:
    """Parent secrets go only with the parent's settings (ADR-046): endpoints, cost, policy.

    Deny by default: a new plugin field must equal the parent's unless it is in CHILD_SETTINGS.
    """
    keys = (own.keys() | parent.keys()) - CHILD_SETTINGS.get((port, plugin), frozenset())
    return all(own.get(key) == parent.get(key) for key in keys)


def effective_integration(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    port: str,
) -> dict[str, Any] | None:
    """Resolve the app a workspace uses for a port at read time; secrets are never copied.

    Order (ADR-046): own row with secrets > own row + parent secrets (same plugin, and
    settings equal to the parent's except CHILD_SETTINGS) > parent row > None.
    """
    from engine import db

    row = db.get_integration_with_parent(conn, workspace_id=workspace_id, port=port)
    parent = None
    if row["parent_plugin"] is not None:
        parent = {
            "workspace_id": row["parent_workspace_id"],
            "slug": row["parent_slug"],
            "name": row["parent_name"],
        }
    base = {"workspace_id": workspace_id, "port": port}
    if row["own_plugin"] is not None:
        own = {**base, **_side(row, "own")}
        own["last_test_ok"] = row["own_last_test_ok"]
        own["last_tested_at"] = row["own_last_tested_at"]
        borrow = (
            own["secrets"] is None
            and parent is not None
            and row["parent_plugin"] == own["plugin"]
            and row["parent_secrets"] is not None
            and parent_key_allowed(port, own["plugin"], own["settings"], row["parent_settings"])
        )
        own["secrets"] = row["parent_secrets"] if borrow else own["secrets"]
        own["inherited_from"] = parent if borrow else None
        return own
    if parent is None:
        return None
    return {
        **base,
        **_side(row, "parent"),
        "last_test_ok": row["link_last_test_ok"],
        "last_tested_at": row["link_last_tested_at"],
        "inherited_from": parent,
    }


def _refuse_env_key_on_custom_endpoint(plugin_cls: type[Any], combined: dict[str, Any]) -> None:
    """Operator env keys go only to the plugin's default `base_url` (ADR-031)."""
    missing = [
        name
        for name in getattr(plugin_cls, "required_secrets", ())
        if not str(combined.get(name) or "").strip()
    ]
    if not missing or "base_url" not in combined:
        return
    field = plugin_cls.Settings.model_fields.get("base_url")
    default = field.get_default(call_default_factory=True) if field is not None else None
    if str(combined["base_url"]).strip().rstrip("/") == str(default).strip().rstrip("/"):
        return
    msg = (
        f"A custom base_url needs its own key: store {', '.join(missing)} for this "
        "integration. The operator's environment key is used only at the default endpoint."
    )
    raise IntegrationMisconfigured(msg)


def plugin_config(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    port: str,
    encryption_key: str | list[str] | None = None,
) -> tuple[type[Any], BaseModel]:
    """Fetch plugin class and validated Settings for a workspace and port (own or inherited)."""
    row = effective_integration(conn, workspace_id=workspace_id, port=port)
    if row is None:
        raise IntegrationMissing(port)

    plugin_cls = get_plugin(port, row["plugin"])

    decrypted_secrets: dict[str, Any] = {}
    if row["secrets"] is not None:
        keys = _resolve_keys(encryption_key)
        decrypted_secrets = decrypt_secrets(row["secrets"], keys)

    combined = {**row["settings"], **decrypted_secrets}
    _refuse_env_key_on_custom_endpoint(plugin_cls, combined)
    settings_instance = validate_settings(plugin_cls.Settings, combined)
    return plugin_cls, settings_instance


def _execute_set_workspace_integration(  # noqa: PLR0913
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    port: str,
    plugin: str,
    settings: dict[str, Any] | None,
    secrets: dict[str, Any] | None,
    updated_by: uuid.UUID,
    encryption_key: str | None,
) -> None:
    plugin_cls = get_plugin(port, plugin)
    settings_cls = plugin_cls.Settings
    non_secret_settings, credentials = split_credentials(
        settings or {}, secret_fields(settings_cls)
    )
    secrets = checked_secrets(plugin_cls, {**credentials, **(secrets or {})})
    validate_settings(settings_cls, {**non_secret_settings, **secrets})
    encrypted_secrets: bytes | None = None

    if secrets:
        keys = _resolve_keys(encryption_key)
        encrypted_secrets = encrypt_secrets(secrets, keys[0])

    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO workspace_integrations (
                workspace_id, port, plugin, settings, secrets, key_version, updated_by, updated_at
            ) VALUES (
                %s, %s, %s, %s, %s, 1, %s, now()
            )
            ON CONFLICT (workspace_id, port) DO UPDATE SET
                plugin = EXCLUDED.plugin,
                settings = EXCLUDED.settings,
                secrets = EXCLUDED.secrets,
                key_version = EXCLUDED.key_version,
                updated_by = EXCLUDED.updated_by,
                updated_at = now()
            """,
            (
                workspace_id,
                port,
                plugin,
                json.dumps(non_secret_settings),
                encrypted_secrets,
                updated_by,
            ),
        )
    conn.commit()


def set_workspace_integration(  # noqa: PLR0913
    conn: psycopg.Connection[Any] | None = None,
    *,
    workspace_id: uuid.UUID,
    port: str,
    plugin: str,
    settings: dict[str, Any] | None = None,
    secrets: dict[str, Any] | None = None,
    updated_by: uuid.UUID,
    encryption_key: str | None = None,
) -> None:
    """Upsert an integration configuration for a workspace."""
    if conn is not None:
        _execute_set_workspace_integration(
            conn,
            workspace_id=workspace_id,
            port=port,
            plugin=plugin,
            settings=settings,
            secrets=secrets,
            updated_by=updated_by,
            encryption_key=encryption_key,
        )
        return

    from engine.db import get_connection

    with get_connection() as new_conn:
        _execute_set_workspace_integration(
            new_conn,
            workspace_id=workspace_id,
            port=port,
            plugin=plugin,
            settings=settings,
            secrets=secrets,
            updated_by=updated_by,
            encryption_key=encryption_key,
        )


LOCK_TIMEOUT = "10s"  # a rotation waits this long for a save, and saves wait for the rotation


@dataclass(frozen=True)
class KeyRotation:
    """Result of a key rotation: rows re-encrypted and rows no current key decrypts (#299)."""

    rotated: int
    skipped: list[tuple[uuid.UUID, str]]  # (workspace, port) only, never a secret
    webhooks_rotated: int
    webhooks_skipped: list[uuid.UUID]  # subscription ids
    earlier: int  # values that did not open with the new key alone before


def _execute_rotate_keys(
    conn: psycopg.Connection[Any],
    *,
    current_keys: list[str],
    new_key: str,
    workspace_id: uuid.UUID | None = None,
) -> KeyRotation:
    earlier = 0
    # Event writes take a key-share lock on webhooks: NO KEY UPDATE does not block them.
    with conn.transaction(), conn.cursor() as cur:
        cur.execute("SELECT set_config('lock_timeout', %s, true)", (LOCK_TIMEOUT,))
        query = (
            "SELECT workspace_id, port, secrets, key_version "
            "FROM workspace_integrations WHERE secrets IS NOT NULL"
        )
        params: list[Any] = []
        if workspace_id is not None:
            query += " AND workspace_id = %s"
            params.append(workspace_id)
        query += ' ORDER BY workspace_id, port COLLATE "C" FOR NO KEY UPDATE'

        cur.execute(query, tuple(params))
        rows = cur.fetchall()

        count = 0
        skipped: list[tuple[uuid.UUID, str]] = []
        for ws_id, port, old_secrets, key_version in rows:
            try:
                new_secrets = rotate_secrets(old_secrets, current_keys, new_key)
            except InvalidToken:
                skipped.append((ws_id, port))
                continue
            earlier += not _opens(old_secrets, new_key)
            cur.execute(
                """
                UPDATE workspace_integrations
                SET secrets = %s, key_version = %s, updated_at = now()
                WHERE workspace_id = %s AND port = %s
                """,
                (new_secrets, key_version + 1, ws_id, port),
            )
            count += 1

        cur.execute(
            "SELECT workspace_id, id, secret FROM webhook_subscriptions "
            "WHERE %(ws)s::uuid IS NULL OR workspace_id = %(ws)s ORDER BY id FOR NO KEY UPDATE",
            {"ws": workspace_id},
        )
        webhooks = cur.fetchall()
        webhooks_skipped: list[uuid.UUID] = []
        for ws_id, subscription_id, old_secret in webhooks:
            try:
                new_secret = rotate_secrets(old_secret, current_keys, new_key)
            except InvalidToken:
                webhooks_skipped.append(subscription_id)
                continue
            earlier += not _opens(old_secret, new_key)
            cur.execute(
                "UPDATE webhook_subscriptions SET secret = %s WHERE workspace_id = %s AND id = %s",
                (new_secret, ws_id, subscription_id),
            )

    conn.commit()
    return KeyRotation(
        rotated=count,
        skipped=skipped,
        webhooks_rotated=len(webhooks) - len(webhooks_skipped),
        webhooks_skipped=webhooks_skipped,
        earlier=earlier,
    )


def rotate_workspace_integration_keys(
    conn: psycopg.Connection[Any] | None = None,
    *,
    current_keys: list[str],
    new_key: str,
    workspace_id: uuid.UUID | None = None,
) -> KeyRotation:
    """Re-encrypt every value stored under the instance key (apps and webhooks) with new_key."""
    if conn is not None:
        return _execute_rotate_keys(
            conn, current_keys=current_keys, new_key=new_key, workspace_id=workspace_id
        )

    from engine.db import get_connection

    with get_connection() as new_conn:
        return _execute_rotate_keys(
            new_conn, current_keys=current_keys, new_key=new_key, workspace_id=workspace_id
        )
