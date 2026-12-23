"""Database access layer for Schema v1 with strict tenant isolation (ADR-009, ADR-010)."""

import json
import os
import uuid
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Any

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

DEFAULT_DATABASE_URL = "postgres://app:app_secret@localhost:5432/macy?sslmode=disable"


def get_connection(database_url: str | None = None) -> psycopg.Connection[Any]:
    """Open a new database connection with autocommit enabled."""
    url: str = database_url or os.environ.get("DATABASE_URL") or DEFAULT_DATABASE_URL
    return psycopg.connect(url, autocommit=True)


def create_workspace(
    conn: psycopg.Connection[Any],
    *,
    slug: str,
    name: str,
    industry_pack: str,
    timezone: str = "America/Sao_Paulo",
) -> uuid.UUID:
    """Create a new workspace and return its ID."""
    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO workspaces (slug, name, industry_pack, timezone)
            VALUES (%(slug)s, %(name)s, %(industry_pack)s, %(timezone)s)
            RETURNING id AS workspace_id
            """,
            {
                "slug": slug,
                "name": name,
                "industry_pack": industry_pack,
                "timezone": timezone,
            },
        )
        row = cur.fetchone()
        if row is None:
            msg = "Failed to insert workspace"
            raise RuntimeError(msg)
        return uuid.UUID(str(row[0]))


def get_workspace(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
) -> dict[str, Any] | None:
    """Retrieve workspace details by ID."""
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            SELECT id AS workspace_id, slug, name, industry_pack, timezone,
                   COALESCE(config, '{}'::jsonb) AS config, created_at
            FROM workspaces
            WHERE id = %(workspace_id)s
            """,
            {"workspace_id": workspace_id},
        )
        return cur.fetchone()


def lock_first_boot(conn: psycopg.Connection[Any]) -> None:
    """Serialize first-boot onboarding until the caller's transaction ends."""
    conn.execute("SELECT pg_advisory_xact_lock(hashtext('macy.first_boot'))")


def list_workspaces(
    conn: psycopg.Connection[Any],
) -> list[dict[str, Any]]:
    """List all workspaces in the system."""
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            SELECT id AS workspace_id, slug, name, industry_pack, timezone,
                   COALESCE(config, '{}'::jsonb) AS config, created_at
            FROM workspaces
            ORDER BY created_at ASC
            """
        )
        return list(cur.fetchall())


def get_workspace_config(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    for_update: bool = False,
) -> dict[str, Any] | None:
    """Retrieve JSON config dictionary for a workspace; `for_update` locks the row."""
    lock = "FOR NO KEY UPDATE" if for_update else ""
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            f"""
            SELECT COALESCE(config, '{{}}'::jsonb) AS config
            FROM workspaces
            WHERE id = %(workspace_id)s
            {lock}
            """,  # noqa: S608
            {"workspace_id": workspace_id},
        )
        row = cur.fetchone()
        return dict(row["config"]) if row is not None else None


def set_workspace_config_key(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    key: str,
    value: Any,
) -> None:
    """Write one top-level config key and leave the others as they are."""
    row = conn.execute(
        """
        UPDATE workspaces
        SET config = COALESCE(config, '{}'::jsonb)
            || jsonb_build_object(%(key)s::text, %(value)s::jsonb)
        WHERE id = %(workspace_id)s
        RETURNING id
        """,
        {"workspace_id": workspace_id, "key": key, "value": Jsonb(value)},
    ).fetchone()
    if row is None:
        msg = f"Workspace {workspace_id} not found"
        raise ValueError(msg)


def set_workspace_color(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    color: str | None,
) -> str | None:
    """Write or remove only `config.color`; return the colour this write replaced.

    Only that key, so a parallel config write is not undone. The row lock makes a second save
    wait, then read the first one's colour.
    """
    row = conn.execute(
        """
        WITH prev AS (
            SELECT id, config->>'color' AS color FROM workspaces
            WHERE id = %(workspace_id)s
            FOR NO KEY UPDATE
        )
        UPDATE workspaces w
        SET config = CASE
            WHEN %(color)s::text IS NULL THEN COALESCE(w.config, '{}'::jsonb) - 'color'
            ELSE COALESCE(w.config, '{}'::jsonb) || jsonb_build_object('color', %(color)s::text)
        END
        FROM prev
        WHERE w.id = prev.id
        RETURNING prev.color
        """,
        {"workspace_id": workspace_id, "color": color},
    ).fetchone()
    return row[0] if row else None


def get_membership(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
) -> dict[str, Any] | None:
    """Retrieve membership of a user in a workspace."""
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            SELECT workspace_id, user_id, role, created_at
            FROM memberships
            WHERE workspace_id = %(workspace_id)s AND user_id = %(user_id)s
            """,
            {"workspace_id": workspace_id, "user_id": user_id},
        )
        return cur.fetchone()


def create_campaign(  # noqa: PLR0913
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    name: str,
    locale: str,
    market: str,
    articles_per_week: int,
    schedule_cron: str,
    monthly_cap_usd: Decimal,
    run_cap_usd: Decimal,
    config: dict[str, Any],
    config_schema_version: int,
    created_by: uuid.UUID,
) -> uuid.UUID:
    """Create a campaign scoped to a workspace."""
    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO campaigns (
                workspace_id, name, locale, market, articles_per_week,
                schedule_cron, monthly_cap_usd, run_cap_usd, config,
                config_schema_version, created_by
            )
            VALUES (
                %(workspace_id)s, %(name)s, %(locale)s, %(market)s, %(articles_per_week)s,
                %(schedule_cron)s, %(monthly_cap_usd)s, %(run_cap_usd)s, %(config)s,
                %(config_schema_version)s, %(created_by)s
            )
            RETURNING id
            """,
            {
                "workspace_id": workspace_id,
                "name": name,
                "locale": locale,
                "market": market,
                "articles_per_week": articles_per_week,
                "schedule_cron": schedule_cron,
                "monthly_cap_usd": monthly_cap_usd,
                "run_cap_usd": run_cap_usd,
                "config": Jsonb(config),
                "config_schema_version": config_schema_version,
                "created_by": created_by,
            },
        )
        row = cur.fetchone()
        if row is None:
            msg = "Failed to insert campaign"
            raise RuntimeError(msg)
        return uuid.UUID(str(row[0]))


def get_campaign(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    campaign_id: uuid.UUID,
) -> dict[str, Any] | None:
    """Retrieve a campaign ensuring workspace boundary."""
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            SELECT workspace_id, id, name, locale, market, articles_per_week,
                   schedule_cron, monthly_cap_usd, run_cap_usd, config,
                   config_schema_version, status, created_by, created_at,
                   updated_by, updated_at
            FROM campaigns
            WHERE workspace_id = %(workspace_id)s AND id = %(campaign_id)s
            """,
            {"workspace_id": workspace_id, "campaign_id": campaign_id},
        )
        return cur.fetchone()


def list_campaigns(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
) -> list[dict[str, Any]]:
    """List all campaigns belonging to a workspace."""
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            SELECT workspace_id, id, name, locale, market, articles_per_week,
                   schedule_cron, monthly_cap_usd, run_cap_usd, config,
                   config_schema_version, status, created_by, created_at,
                   updated_by, updated_at
            FROM campaigns
            WHERE workspace_id = %(workspace_id)s
            ORDER BY created_at DESC
            """,
            {"workspace_id": workspace_id},
        )
        return list(cur.fetchall())


def update_campaign(  # noqa: PLR0913
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    campaign_id: uuid.UUID,
    name: str,
    locale: str,
    market: str,
    articles_per_week: int,
    schedule_cron: str,
    monthly_cap_usd: Decimal,
    run_cap_usd: Decimal,
    config: dict[str, Any],
    config_schema_version: int,
    updated_by: uuid.UUID,
) -> bool:
    """Modify an existing campaign within a workspace."""
    with conn.cursor() as cur:
        cur.execute(
            """
            UPDATE campaigns
            SET name = %(name)s,
                locale = %(locale)s,
                market = %(market)s,
                articles_per_week = %(articles_per_week)s,
                schedule_cron = %(schedule_cron)s,
                monthly_cap_usd = %(monthly_cap_usd)s,
                run_cap_usd = %(run_cap_usd)s,
                config = %(config)s,
                config_schema_version = %(config_schema_version)s,
                updated_by = %(updated_by)s,
                updated_at = now()
            WHERE workspace_id = %(workspace_id)s AND id = %(campaign_id)s
            """,
            {
                "workspace_id": workspace_id,
                "campaign_id": campaign_id,
                "name": name,
                "locale": locale,
                "market": market,
                "articles_per_week": articles_per_week,
                "schedule_cron": schedule_cron,
                "monthly_cap_usd": monthly_cap_usd,
                "run_cap_usd": run_cap_usd,
                "config": Jsonb(config),
                "config_schema_version": config_schema_version,
                "updated_by": updated_by,
            },
        )
        return cur.rowcount > 0


def list_workspace_integrations(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
) -> list[dict[str, Any]]:
    """List configured integration plugins for a workspace (without raw secrets)."""
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            SELECT workspace_id, port, plugin, settings, key_version,
                   last_test_ok, last_tested_at, updated_by, updated_at
            FROM workspace_integrations
            WHERE workspace_id = %(workspace_id)s
            ORDER BY port
            """,
            {"workspace_id": workspace_id},
        )
        return list(cur.fetchall())


def get_workspace_integration(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    port: str,
) -> dict[str, Any] | None:
    """Retrieve a single workspace integration row by workspace and port."""
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            SELECT workspace_id, port, plugin, settings, secrets, key_version,
                   last_test_ok, last_tested_at, updated_by, updated_at
            FROM workspace_integrations
            WHERE workspace_id = %(workspace_id)s AND port = %(port)s
            """,
            {"workspace_id": workspace_id, "port": port},
        )
        return cur.fetchone()


def upsert_workspace_integration(  # noqa: PLR0913
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    port: str,
    plugin: str,
    settings: dict[str, Any],
    secrets: bytes | None,
    updated_by: uuid.UUID,
) -> dict[str, Any]:
    """Create or replace a workspace integration row (without returning raw secrets)."""
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            INSERT INTO workspace_integrations (
                workspace_id, port, plugin, settings, secrets, key_version, updated_by, updated_at
            )
            VALUES (
                %(workspace_id)s, %(port)s, %(plugin)s, %(settings)s,
                %(secrets)s, 1, %(updated_by)s, now()
            )
            ON CONFLICT (workspace_id, port) DO UPDATE
            SET plugin = EXCLUDED.plugin,
                settings = EXCLUDED.settings,
                secrets = EXCLUDED.secrets,
                key_version = EXCLUDED.key_version,
                updated_by = EXCLUDED.updated_by,
                updated_at = now()
            RETURNING workspace_id, port, plugin, settings, key_version,
                      last_test_ok, last_tested_at, updated_by, updated_at
            """,
            {
                "workspace_id": workspace_id,
                "port": port,
                "plugin": plugin,
                "settings": Jsonb(settings),
                "secrets": secrets,
                "updated_by": updated_by,
            },
        )
        row = cur.fetchone()
        if row is None:
            msg = f"Failed to upsert workspace integration for port '{port}'"
            raise RuntimeError(msg)
        return row


def update_workspace_integration_test_status(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    port: str,
    last_test_ok: bool,
    last_tested_at: datetime,
) -> dict[str, Any] | None:
    """Record healthcheck result (last_test_ok and last_tested_at) for a workspace integration."""
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            UPDATE workspace_integrations
            SET last_test_ok = %(last_test_ok)s,
                last_tested_at = %(last_tested_at)s
            WHERE workspace_id = %(workspace_id)s AND port = %(port)s
            RETURNING workspace_id, port, plugin, settings, key_version,
                      last_test_ok, last_tested_at, updated_by, updated_at
            """,
            {
                "workspace_id": workspace_id,
                "port": port,
                "last_test_ok": last_test_ok,
                "last_tested_at": last_tested_at,
            },
        )
        return cur.fetchone()


def get_integration_with_parent(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    port: str,
) -> dict[str, Any]:
    """Own row, active parent link, and parent row for one port, side by side (ADR-046).

    A link is active only while its creator is still owner or admin of the parent.
    """
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            SELECT q.workspace_id, q.port,
                   own.plugin AS own_plugin, own.settings AS own_settings,
                   own.secrets AS own_secrets, own.key_version AS own_key_version,
                   own.last_test_ok AS own_last_test_ok,
                   own.last_tested_at AS own_last_tested_at,
                   own.updated_by AS own_updated_by, own.updated_at AS own_updated_at,
                   l.parent_workspace_id, pw.slug AS parent_slug, pw.name AS parent_name,
                   l.last_test_ok AS link_last_test_ok, l.last_tested_at AS link_last_tested_at,
                   par.plugin AS parent_plugin, par.settings AS parent_settings,
                   par.secrets AS parent_secrets, par.key_version AS parent_key_version,
                   par.updated_by AS parent_updated_by, par.updated_at AS parent_updated_at
            FROM (SELECT %(workspace_id)s::uuid AS workspace_id, %(port)s::text AS port) q
            LEFT JOIN workspace_integrations own
              ON own.workspace_id = q.workspace_id AND own.port = q.port
            LEFT JOIN workspace_integration_links l
              ON l.workspace_id = q.workspace_id AND l.port = q.port
             AND EXISTS (
                 SELECT 1 FROM memberships m
                 WHERE m.workspace_id = l.parent_workspace_id AND m.user_id = l.created_by
                   AND m.role IN ('owner', 'admin')
             )
            LEFT JOIN workspaces pw ON pw.id = l.parent_workspace_id
            LEFT JOIN workspace_integrations par
              ON par.workspace_id = l.parent_workspace_id AND par.port = q.port
            """,
            {"workspace_id": workspace_id, "port": port},
        )
        row = cur.fetchone()
    return dict(row or {})


def list_effective_integration_ports(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
) -> list[str]:
    """Ports with an own app or an active parent link to a parent app (ADR-046)."""
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT port FROM workspace_integrations WHERE workspace_id = %(workspace_id)s
            UNION
            SELECT l.port FROM workspace_integration_links l
            JOIN workspace_integrations par
              ON par.workspace_id = l.parent_workspace_id AND par.port = l.port
            WHERE l.workspace_id = %(workspace_id)s
              AND EXISTS (
                  SELECT 1 FROM memberships m
                  WHERE m.workspace_id = l.parent_workspace_id AND m.user_id = l.created_by
                    AND m.role IN ('owner', 'admin')
              )
            ORDER BY port
            """,
            {"workspace_id": workspace_id},
        )
        return [str(r[0]) for r in cur.fetchall()]


def upsert_integration_link(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    port: str,
    parent_workspace_id: uuid.UUID,
    created_by: uuid.UUID,
) -> uuid.UUID | None:
    """Point one port of a workspace at a parent; return the previous parent (ADR-046)."""
    row = conn.execute(
        """
        WITH prev AS (
            SELECT parent_workspace_id FROM workspace_integration_links
            WHERE workspace_id = %(workspace_id)s AND port = %(port)s
        )
        INSERT INTO workspace_integration_links (
            workspace_id, port, parent_workspace_id, created_by
        )
        VALUES (%(workspace_id)s, %(port)s, %(parent_workspace_id)s, %(created_by)s)
        ON CONFLICT (workspace_id, port) DO UPDATE
        SET parent_workspace_id = EXCLUDED.parent_workspace_id,
            created_by = EXCLUDED.created_by,
            created_at = now(),
            last_test_ok = NULL,
            last_tested_at = NULL
        RETURNING (SELECT parent_workspace_id FROM prev)
        """,
        {
            "workspace_id": workspace_id,
            "port": port,
            "parent_workspace_id": parent_workspace_id,
            "created_by": created_by,
        },
    ).fetchone()
    return row[0] if row else None


def delete_integration_links(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    port: str | None,
) -> list[tuple[str, uuid.UUID]]:
    """Remove the parent link of one port, or of every port; return (port, parent) pairs."""
    with conn.cursor() as cur:
        cur.execute(
            """
            DELETE FROM workspace_integration_links
            WHERE workspace_id = %(workspace_id)s
              AND (%(port)s::text IS NULL OR port = %(port)s::text)
            RETURNING port, parent_workspace_id
            """,
            {"workspace_id": workspace_id, "port": port},
        )
        return sorted((str(r[0]), r[1]) for r in cur.fetchall())


def delete_workspace_integrations(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    ports: list[str],
) -> None:
    """Remove own integration rows so linked ports fall back to the parent (ADR-046)."""
    for port in sorted(ports):  # a key rotation locks the rows in this order too
        conn.execute(
            "DELETE FROM workspace_integrations WHERE workspace_id = %s AND port = %s",
            (workspace_id, port),
        )


def update_integration_link_test_status(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    port: str,
    last_test_ok: bool,
    last_tested_at: datetime,
) -> None:
    """Record a Test connection result for an inherited app on its link row."""
    conn.execute(
        """
        UPDATE workspace_integration_links
        SET last_test_ok = %(last_test_ok)s, last_tested_at = %(last_tested_at)s
        WHERE workspace_id = %(workspace_id)s AND port = %(port)s
        """,
        {
            "workspace_id": workspace_id,
            "port": port,
            "last_test_ok": last_test_ok,
            "last_tested_at": last_tested_at,
        },
    )


def create_run(  # noqa: PLR0913
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    campaign_id: uuid.UUID,
    trigger: str,
    window_start: datetime,
    window_end: datetime,
    run_cap_usd: Decimal,
    code_version: str,
    pack_version: str,
    created_by: uuid.UUID | None = None,
    status: str = "queued",
) -> uuid.UUID:
    """Create a new run belonging to a campaign and workspace."""
    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO runs (
                workspace_id, campaign_id, trigger, window_start,
                window_end, run_cap_usd, code_version, pack_version, created_by, status
            )
            VALUES (
                %(workspace_id)s, %(campaign_id)s, %(trigger)s, %(window_start)s,
                %(window_end)s, %(run_cap_usd)s, %(code_version)s, %(pack_version)s,
                %(created_by)s, %(status)s
            )
            RETURNING id
            """,
            {
                "workspace_id": workspace_id,
                "campaign_id": campaign_id,
                "trigger": trigger,
                "window_start": window_start,
                "window_end": window_end,
                "run_cap_usd": run_cap_usd,
                "code_version": code_version,
                "pack_version": pack_version,
                "created_by": created_by,
                "status": status,
            },
        )
        row = cur.fetchone()
        if row is None:
            msg = "Failed to insert run"
            raise RuntimeError(msg)
        return uuid.UUID(str(row[0]))


def get_run(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    run_id: uuid.UUID,
) -> dict[str, Any] | None:
    """Retrieve a run scoped to a workspace."""
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            SELECT workspace_id, id, campaign_id, trigger, status, stage,
                   window_start, window_end, run_cap_usd, cost_usd,
                   code_version, pack_version, blocked_reason, error,
                   created_by, started_at, finished_at, created_at
            FROM runs
            WHERE workspace_id = %(workspace_id)s AND id = %(run_id)s
            """,
            {"workspace_id": workspace_id, "run_id": run_id},
        )
        return cur.fetchone()


def list_runs(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    campaign_id: uuid.UUID | None = None,
) -> list[dict[str, Any]]:
    """List runs for a workspace, optionally filtered by campaign."""
    with conn.cursor(row_factory=dict_row) as cur:
        if campaign_id is not None:
            cur.execute(
                """
                SELECT workspace_id, id, campaign_id, trigger, status, stage,
                       window_start, window_end, run_cap_usd, cost_usd,
                       code_version, pack_version, blocked_reason, error,
                       created_by, started_at, finished_at, created_at
                FROM runs
                WHERE workspace_id = %(workspace_id)s AND campaign_id = %(campaign_id)s
                ORDER BY created_at DESC
                """,
                {"workspace_id": workspace_id, "campaign_id": campaign_id},
            )
        else:
            cur.execute(
                """
                SELECT workspace_id, id, campaign_id, trigger, status, stage,
                       window_start, window_end, run_cap_usd, cost_usd,
                       code_version, pack_version, blocked_reason, error,
                       created_by, started_at, finished_at, created_at
                FROM runs
                WHERE workspace_id = %(workspace_id)s
                ORDER BY created_at DESC
                """,
                {"workspace_id": workspace_id},
            )
        return list(cur.fetchall())


def update_run_status(  # noqa: PLR0913
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    run_id: uuid.UUID,
    expected_status: str | None,
    new_status: str,
    stage: str | None = None,
    blocked_reason: str | None = None,
    error: dict[str, Any] | None = None,
    cost_usd: Decimal | None = None,
    run_cap_usd: Decimal | None = None,
    started_at: datetime | None = None,
    finished_at: datetime | None = None,
) -> bool:
    """Guarded state transition on run status within a workspace."""
    with conn.cursor() as cur:
        query = """
            UPDATE runs
            SET status = %(new_status)s,
                stage = COALESCE(%(stage)s, stage),
                blocked_reason = CASE
                    WHEN %(new_status)s = 'blocked' THEN
                        COALESCE(%(blocked_reason)s, blocked_reason)
                    WHEN %(new_status)s IN ('running', 'completed') THEN NULL
                    ELSE blocked_reason
                END,
                error = COALESCE(%(error)s, error),
                cost_usd = COALESCE(%(cost_usd)s, cost_usd),
                run_cap_usd = COALESCE(%(run_cap_usd)s, run_cap_usd),
                started_at = COALESCE(%(started_at)s, started_at),
                finished_at = COALESCE(%(finished_at)s, finished_at)
            WHERE workspace_id = %(workspace_id)s
              AND id = %(run_id)s
        """
        params: dict[str, Any] = {
            "workspace_id": workspace_id,
            "run_id": run_id,
            "new_status": new_status,
            "stage": stage,
            "blocked_reason": blocked_reason,
            "error": Jsonb(error) if error is not None else None,
            "cost_usd": cost_usd,
            "run_cap_usd": run_cap_usd,
            "started_at": started_at,
            "finished_at": finished_at,
            "expected_status": expected_status,
        }
        if expected_status is not None:
            query += " AND status = %(expected_status)s"

        cur.execute(query, params)
        return cur.rowcount > 0


def claim_next_queued_run(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID | None = None,
) -> dict[str, Any] | None:
    """Claim the next queued run for execution using FOR UPDATE SKIP LOCKED."""
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            SELECT workspace_id, id, campaign_id, trigger, status, stage,
                   window_start, window_end, run_cap_usd, cost_usd,
                   code_version, pack_version, blocked_reason, error,
                   created_by, started_at, finished_at, created_at
            FROM runs
            WHERE status = 'queued'
              AND (%(workspace_id)s::uuid IS NULL OR workspace_id = %(workspace_id)s)
            ORDER BY created_at ASC
            FOR UPDATE SKIP LOCKED
            LIMIT 1
            """,
            {"workspace_id": workspace_id},
        )
        return cur.fetchone()


def get_run_total_cost(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    run_id: uuid.UUID,
) -> Decimal:
    """Sum total cost in usage_ledger for a given run."""
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT COALESCE(SUM(cost_usd), 0.000000)
            FROM usage_ledger
            WHERE workspace_id = %(workspace_id)s AND run_id = %(run_id)s
            """,
            {"workspace_id": workspace_id, "run_id": run_id},
        )
        row = cur.fetchone()
        return Decimal(str(row[0])) if row and row[0] is not None else Decimal("0.000000")


def get_paid_llm_rate(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    stage: str,
    vendor: str,
    model: str | None,
) -> tuple[Decimal, int, int]:
    """(cost, tokens, calls) of paid LLM rows in 90 days; model None = any (M18-06, ADR-047)."""
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT COALESCE(SUM(cost_usd), 0),
                   COALESCE(SUM(COALESCE(input_tokens, 0) + COALESCE(output_tokens, 0)), 0),
                   COUNT(*)
            FROM usage_ledger
            WHERE workspace_id = %(workspace_id)s
              AND kind = 'llm' AND stage = %(stage)s AND vendor = %(vendor)s
              AND (%(model)s::text IS NULL OR model = %(model)s)
              AND cost_usd > 0
              AND COALESCE(input_tokens, 0) + COALESCE(output_tokens, 0) > 0
              AND created_at >= now() - interval '90 days'
            """,
            {"workspace_id": workspace_id, "stage": stage, "vendor": vendor, "model": model},
        )
        row = cur.fetchone()
    assert row is not None  # noqa: S101 - aggregate always returns a row
    return Decimal(str(row[0])), int(row[1]), int(row[2])


def get_median_output_tokens(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    stage: str,
) -> int | None:
    """Median output tokens of earlier LLM rows of `stage` in 90 days; None with no rows."""
    row = conn.execute(
        """
        SELECT percentile_cont(0.5) WITHIN GROUP (ORDER BY output_tokens)
        FROM usage_ledger
        WHERE workspace_id = %s AND kind = 'llm' AND stage = %s
          AND COALESCE(output_tokens, 0) > 0
          AND created_at >= now() - interval '90 days'
        """,
        (workspace_id, stage),
    ).fetchone()
    return None if row is None or row[0] is None else round(row[0])


def get_monthly_spend(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    reference_date: datetime | None = None,
) -> Decimal:
    """Calculate cumulative spend for the workspace in the current calendar month."""
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT COALESCE(SUM(cost_usd), 0.000000)
            FROM usage_ledger
            WHERE workspace_id = %(workspace_id)s
              AND created_at >= date_trunc('month', COALESCE(%(ref_date)s, now()))
              AND created_at < (
                  date_trunc('month', COALESCE(%(ref_date)s, now())) + interval '1 month'
              )
            """,
            {"workspace_id": workspace_id, "ref_date": reference_date},
        )
        row = cur.fetchone()
        return Decimal(str(row[0])) if row and row[0] is not None else Decimal("0.000000")


def get_entity_usage_cost(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    entity_type: str,
    entity_id: uuid.UUID,
) -> Decimal:
    """Sum usage_ledger cost tagged to one entity (for example re-verifications of a draft)."""
    row = conn.execute(
        """
        SELECT COALESCE(SUM(cost_usd), 0.000000)
        FROM usage_ledger
        WHERE workspace_id = %s AND entity_type = %s AND entity_id = %s
        """,
        (workspace_id, entity_type, entity_id),
    ).fetchone()
    return Decimal(str(row[0])) if row else Decimal("0.000000")


def get_average_entity_stage_cost(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    stage: str,
    entity_type: str,
    days: int = 90,
) -> Decimal | None:
    """Average paid cost of `stage` per entity over the last `days`; None with no paid rows."""
    row = conn.execute(
        """
        SELECT SUM(cost_usd) / NULLIF(COUNT(DISTINCT entity_id), 0)
        FROM usage_ledger
        WHERE workspace_id = %s AND stage = %s AND entity_type = %s
          AND cost_usd > 0 AND created_at >= now() - make_interval(days => %s)
        """,
        (workspace_id, stage, entity_type, days),
    ).fetchone()
    return Decimal(str(row[0])) if row and row[0] is not None else None


def insert_event(  # noqa: PLR0913
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    event_type: str,
    entity_type: str,
    entity_id: uuid.UUID,
    payload: dict[str, Any],
    actor_user_id: uuid.UUID | None = None,
) -> uuid.UUID:
    """Append-only insert into events for a workspace."""
    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO events (
                workspace_id, type, entity_type, entity_id, payload, actor_user_id
            )
            VALUES (
                %(workspace_id)s, %(type)s, %(entity_type)s,
                %(entity_id)s, %(payload)s, %(actor_user_id)s
            )
            RETURNING id
            """,
            {
                "workspace_id": workspace_id,
                "type": event_type,
                "entity_type": entity_type,
                "entity_id": entity_id,
                "payload": Jsonb(payload),
                "actor_user_id": actor_user_id,
            },
        )
        row = cur.fetchone()
        if row is None:
            msg = "Failed to insert event"
            raise RuntimeError(msg)
        return uuid.UUID(str(row[0]))


def list_events(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    limit: int = 50,
    event_type: str | None = None,
    entity_id: uuid.UUID | None = None,
) -> list[dict[str, Any]]:
    """List recent events for a workspace, optionally filtered by event_type and entity_id."""
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            SELECT workspace_id, id, type, actor_user_id, entity_type,
                   entity_id, payload, occurred_at
            FROM events
            WHERE workspace_id = %(workspace_id)s
              AND (%(event_type)s::text IS NULL OR type = %(event_type)s)
              AND (%(entity_id)s::uuid IS NULL OR entity_id = %(entity_id)s)
            ORDER BY occurred_at DESC
            LIMIT %(limit)s
            """,
            {
                "workspace_id": workspace_id,
                "limit": limit,
                "event_type": event_type,
                "entity_id": entity_id,
            },
        )
        return list(cur.fetchall())


def record_usage(  # noqa: PLR0913
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    stage: str,
    kind: str,
    vendor: str,
    cost_usd: Decimal,
    run_id: uuid.UUID | None = None,
    model: str | None = None,
    generation_id: str | None = None,
    input_tokens: int | None = None,
    output_tokens: int | None = None,
    cached_tokens: int | None = None,
    units: Decimal | None = None,
    latency_ms: int | None = None,
    prompt_version: str | None = None,
    entity_type: str | None = None,
    entity_id: uuid.UUID | None = None,
) -> uuid.UUID:
    """Record LLM or API consumption in usage ledger."""
    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO usage_ledger (
                workspace_id, run_id, stage, kind, vendor, model,
                generation_id, input_tokens, output_tokens, cached_tokens,
                units, cost_usd, latency_ms, prompt_version, entity_type, entity_id
            )
            VALUES (
                %(workspace_id)s, %(run_id)s, %(stage)s, %(kind)s, %(vendor)s, %(model)s,
                %(generation_id)s, %(input_tokens)s, %(output_tokens)s, %(cached_tokens)s,
                %(units)s, %(cost_usd)s, %(latency_ms)s, %(prompt_version)s,
                %(entity_type)s, %(entity_id)s
            )
            RETURNING id
            """,
            {
                "workspace_id": workspace_id,
                "run_id": run_id,
                "stage": stage,
                "kind": kind,
                "vendor": vendor,
                "model": model,
                "generation_id": generation_id,
                "input_tokens": input_tokens,
                "output_tokens": output_tokens,
                "cached_tokens": cached_tokens,
                "units": units,
                "cost_usd": cost_usd,
                "latency_ms": latency_ms,
                "prompt_version": prompt_version,
                "entity_type": entity_type,
                "entity_id": entity_id,
            },
        )
        row = cur.fetchone()
        if row is None:
            msg = "Failed to insert usage ledger entry"
            raise RuntimeError(msg)
        return uuid.UUID(str(row[0]))


def record_llm_payload(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    usage_id: uuid.UUID,
    request: dict[str, Any],
    response: dict[str, Any],
) -> None:
    """Store LLM request and response JSON payloads linked to usage ledger."""
    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO llm_payloads (usage_id, request, response)
            SELECT %(usage_id)s, %(request)s, %(response)s
            FROM usage_ledger
            WHERE workspace_id = %(workspace_id)s AND id = %(usage_id)s
            """,
            {
                "workspace_id": workspace_id,
                "usage_id": usage_id,
                "request": Jsonb(request),
                "response": Jsonb(response),
            },
        )


def get_llm_payload(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    usage_id: uuid.UUID,
) -> dict[str, Any] | None:
    """Retrieve LLM payload ensuring workspace tenancy boundary."""
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            SELECT p.usage_id, p.request, p.response
            FROM llm_payloads p
            JOIN usage_ledger u ON p.usage_id = u.id
            WHERE u.workspace_id = %(workspace_id)s AND p.usage_id = %(usage_id)s
            """,
            {"workspace_id": workspace_id, "usage_id": usage_id},
        )
        return cur.fetchone()


def list_usage(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    run_id: uuid.UUID | None = None,
) -> list[dict[str, Any]]:
    """Query usage records for a workspace, optionally filtered by run."""
    with conn.cursor(row_factory=dict_row) as cur:
        if run_id is not None:
            cur.execute(
                """
                SELECT workspace_id, id, run_id, stage, kind, vendor, model,
                       generation_id, input_tokens, output_tokens, cached_tokens,
                       units, cost_usd, latency_ms, prompt_version, entity_type,
                       entity_id, created_at
                FROM usage_ledger
                WHERE workspace_id = %(workspace_id)s AND run_id = %(run_id)s
                ORDER BY created_at DESC
                """,
                {"workspace_id": workspace_id, "run_id": run_id},
            )
        else:
            cur.execute(
                """
                SELECT workspace_id, id, run_id, stage, kind, vendor, model,
                       generation_id, input_tokens, output_tokens, cached_tokens,
                       units, cost_usd, latency_ms, prompt_version, entity_type,
                       entity_id, created_at
                FROM usage_ledger
                WHERE workspace_id = %(workspace_id)s
                ORDER BY created_at DESC
                """,
                {"workspace_id": workspace_id},
            )
        return list(cur.fetchall())


def get_workspace_by_slug(
    conn: psycopg.Connection[Any],
    *,
    slug: str,
) -> dict[str, Any] | None:
    """Retrieve workspace details by unique slug."""
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            SELECT id AS workspace_id, slug, name, industry_pack, timezone, created_at
            FROM workspaces
            WHERE slug = %(slug)s
            """,
            {"slug": slug},
        )
        return cur.fetchone()


def get_user_by_email(
    conn: psycopg.Connection[Any],
    *,
    email: str,
) -> dict[str, Any] | None:
    """Retrieve user by email address (case-insensitive)."""
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            SELECT id AS user_id, email, name, ui_locale, created_at, last_login_at
            FROM users
            WHERE lower(email) = lower(%(email)s)
            """,
            {"email": email},
        )
        return cur.fetchone()


def get_user_auth_by_email(
    conn: psycopg.Connection[Any],
    *,
    email: str,
) -> dict[str, Any] | None:
    """Retrieve user record including password_hash for local authentication."""
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            SELECT id AS user_id, email, name, ui_locale, password_hash
            FROM users
            WHERE lower(email) = lower(%(email)s)
            """,
            {"email": email},
        )
        return cur.fetchone()


def set_user_password_hash(
    conn: psycopg.Connection[Any],
    *,
    user_id: uuid.UUID,
    password_hash: str,
) -> bool:
    """Persist PBKDF2 password hash for a user."""
    with conn.cursor() as cur:
        cur.execute(
            """
            UPDATE users
            SET password_hash = %(password_hash)s
            WHERE id = %(user_id)s
            """,
            {"user_id": user_id, "password_hash": password_hash},
        )
        return cur.rowcount > 0


def get_user_by_id(
    conn: psycopg.Connection[Any],
    *,
    user_id: uuid.UUID,
) -> dict[str, Any] | None:
    """Retrieve user by UUID."""
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            SELECT id AS user_id, email, name, ui_locale, created_at, last_login_at
            FROM users
            WHERE id = %(user_id)s
            """,
            {"user_id": user_id},
        )
        return cur.fetchone()


def create_or_get_user(
    conn: psycopg.Connection[Any],
    *,
    email: str,
    name: str | None = None,
    ui_locale: str = "pt-BR",
) -> dict[str, Any]:
    """Create a new user or return existing user by email."""
    existing = get_user_by_email(conn, email=email)
    if existing is not None:
        return existing

    clean_email = email.strip().lower()
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            INSERT INTO users (email, name, ui_locale)
            VALUES (%(email)s, %(name)s, %(ui_locale)s)
            ON CONFLICT ((lower(email))) DO UPDATE
            SET name = COALESCE(EXCLUDED.name, users.name)
            RETURNING id AS user_id, email, name, ui_locale, created_at, last_login_at
            """,
            {"email": clean_email, "name": name, "ui_locale": ui_locale},
        )
        row = cur.fetchone()
        if row is None:
            msg = f"Failed to create user {clean_email}"
            raise RuntimeError(msg)
        return row


def update_user_ui_locale(
    conn: psycopg.Connection[Any],
    *,
    user_id: uuid.UUID,
    ui_locale: str,
) -> None:
    """Update preferred UI locale for a user."""
    with conn.cursor() as cur:
        cur.execute(
            """
            UPDATE users
            SET ui_locale = %(ui_locale)s
            WHERE id = %(user_id)s
            """,
            {"user_id": user_id, "ui_locale": ui_locale},
        )


def create_membership(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
    role: str = "owner",
) -> dict[str, Any]:
    """Create or return a membership for a user in a workspace."""
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            INSERT INTO memberships (workspace_id, user_id, role)
            VALUES (%(workspace_id)s, %(user_id)s, %(role)s)
            ON CONFLICT (workspace_id, user_id) DO UPDATE
            SET role = EXCLUDED.role
            RETURNING workspace_id, user_id, role, created_at
            """,
            {"workspace_id": workspace_id, "user_id": user_id, "role": role},
        )
        row = cur.fetchone()
        if row is None:
            msg = f"Failed to create membership for user {user_id}"
            raise RuntimeError(msg)
        return row


def list_user_memberships(
    conn: psycopg.Connection[Any],
    *,
    user_id: uuid.UUID,
) -> list[dict[str, Any]]:
    """List all workspace memberships for a user."""
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            SELECT m.workspace_id, m.user_id, m.role, m.created_at,
                   w.slug, w.name,
                   w.slug AS workspace_slug, w.name AS workspace_name,
                   w.industry_pack, w.timezone,
                   w.config->>'color' AS color
            FROM memberships m
            JOIN workspaces w ON w.id = m.workspace_id
            WHERE m.user_id = %(user_id)s
            ORDER BY w.name
            """,
            {"user_id": user_id},
        )
        return list(cur.fetchall())


def get_current_brand_profile(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
) -> dict[str, Any] | None:
    """Retrieve the active (is_current = true) brand profile for a workspace."""
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            SELECT workspace_id, id, version, is_current, schema_version,
                   payload, created_by, created_at
            FROM brand_profiles
            WHERE workspace_id = %(workspace_id)s AND is_current = true
            """,
            {"workspace_id": workspace_id},
        )
        return cur.fetchone()


def get_brand_profile(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    brand_profile_id: uuid.UUID,
) -> dict[str, Any] | None:
    """Retrieve a specific brand profile version by ID within a workspace."""
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            SELECT workspace_id, id, version, is_current, schema_version,
                   payload, created_by, created_at
            FROM brand_profiles
            WHERE workspace_id = %(workspace_id)s AND id = %(brand_profile_id)s
            """,
            {"workspace_id": workspace_id, "brand_profile_id": brand_profile_id},
        )
        return cur.fetchone()


def list_brand_profiles(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
) -> list[dict[str, Any]]:
    """List all brand profile versions for a workspace ordered newest first."""
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            SELECT workspace_id, id, version, is_current, schema_version,
                   payload, created_by, created_at
            FROM brand_profiles
            WHERE workspace_id = %(workspace_id)s
            ORDER BY version DESC
            """,
            {"workspace_id": workspace_id},
        )
        return list(cur.fetchall())


def save_brand_profile(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    payload: dict[str, Any],
    schema_version: int,
    created_by: uuid.UUID,
) -> dict[str, Any]:
    """Demote prior current version and insert next brand profile version."""
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            UPDATE brand_profiles
            SET is_current = false
            WHERE workspace_id = %(workspace_id)s AND is_current = true
            """,
            {"workspace_id": workspace_id},
        )
        cur.execute(
            """
            INSERT INTO brand_profiles (
                workspace_id, version, is_current, schema_version, payload, created_by
            )
            VALUES (
                %(workspace_id)s,
                (
                    SELECT COALESCE(MAX(version), 0) + 1
                    FROM brand_profiles
                    WHERE workspace_id = %(workspace_id)s
                ),
                true,
                %(schema_version)s,
                %(payload)s,
                %(created_by)s
            )
            RETURNING workspace_id, id, version, is_current, schema_version,
                      payload, created_by, created_at
            """,
            {
                "workspace_id": workspace_id,
                "schema_version": schema_version,
                "payload": Jsonb(payload),
                "created_by": created_by,
            },
        )
        row = cur.fetchone()
        if row is None:
            msg = "Failed to insert brand profile"
            raise RuntimeError(msg)
        return row


def get_workspace_owner(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
) -> dict[str, Any] | None:
    """Retrieve the primary owner/admin membership for a workspace."""
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            SELECT workspace_id, user_id, role, created_at
            FROM memberships
            WHERE workspace_id = %(workspace_id)s AND role IN ('owner', 'admin')
            ORDER BY created_at ASC
            LIMIT 1
            """,
            {"workspace_id": workspace_id},
        )
        return cur.fetchone()


def count_workspace_admins(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
) -> int:
    """Count members holding 'owner' or 'admin' role in a workspace."""
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT COUNT(*)
            FROM memberships
            WHERE workspace_id = %(workspace_id)s AND role IN ('owner', 'admin')
            """,
            {"workspace_id": workspace_id},
        )
        row = cur.fetchone()
        return int(row[0]) if row is not None else 0


def list_workspace_members(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
) -> list[dict[str, Any]]:
    """List members of a workspace joined with user identity details."""
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            SELECT m.workspace_id, m.user_id, m.role, m.created_at,
                   u.email, u.name
            FROM memberships m
            JOIN users u ON u.id = m.user_id
            WHERE m.workspace_id = %(workspace_id)s
            ORDER BY m.created_at ASC
            """,
            {"workspace_id": workspace_id},
        )
        return list(cur.fetchall())


def delete_workspace_member(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
) -> bool:
    """Remove a membership row for a user in a workspace."""
    with conn.cursor() as cur:
        cur.execute(
            """
            DELETE FROM memberships
            WHERE workspace_id = %(workspace_id)s AND user_id = %(user_id)s
            """,
            {"workspace_id": workspace_id, "user_id": user_id},
        )
        return cur.rowcount > 0


def create_workspace_invite(  # noqa: PLR0913
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    email: str,
    role: str,
    token_hash: str,
    invited_by: uuid.UUID,
    expires_at: datetime,
) -> dict[str, Any]:
    """Persist a SHA-256-hashed workspace invitation row."""
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            INSERT INTO workspace_invites (
                workspace_id, email, role, token_hash, invited_by, expires_at
            )
            VALUES (
                %(workspace_id)s, %(email)s, %(role)s, %(token_hash)s,
                %(invited_by)s, %(expires_at)s
            )
            RETURNING workspace_id, id, email, role, invited_by,
                      expires_at, accepted_at, revoked_at, created_at
            """,
            {
                "workspace_id": workspace_id,
                "email": email,
                "role": role,
                "token_hash": token_hash,
                "invited_by": invited_by,
                "expires_at": expires_at,
            },
        )
        row = cur.fetchone()
        assert row is not None  # noqa: S101
        return row


def list_workspace_invites(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
) -> list[dict[str, Any]]:
    """List the open invitations of a workspace without exposing token_hash (#311)."""
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            SELECT workspace_id, id, email, role, invited_by,
                   expires_at, accepted_at, revoked_at, created_at
            FROM workspace_invites
            WHERE workspace_id = %(workspace_id)s
              AND accepted_at IS NULL AND revoked_at IS NULL AND expires_at > now()
            ORDER BY created_at DESC
            """,
            {"workspace_id": workspace_id},
        )
        return list(cur.fetchall())


def get_workspace_invite_by_token_hash(
    conn: psycopg.Connection[Any],
    *,
    token_hash: str,
    for_update: bool = False,
) -> dict[str, Any] | None:
    """Look up an invitation by SHA-256 token_hash joined with workspace metadata."""
    with conn.cursor(row_factory=dict_row) as cur:
        if for_update:
            cur.execute(
                """
                SELECT i.workspace_id, i.id, i.email, i.role, i.token_hash,
                       i.invited_by, i.expires_at, i.accepted_at, i.revoked_at, i.created_at,
                       w.slug AS workspace_slug, w.name AS workspace_name
                FROM workspace_invites i
                JOIN workspaces w ON w.id = i.workspace_id
                WHERE i.token_hash = %(token_hash)s
                FOR UPDATE OF i
                """,
                {"token_hash": token_hash},
            )
        else:
            cur.execute(
                """
                SELECT i.workspace_id, i.id, i.email, i.role, i.token_hash,
                       i.invited_by, i.expires_at, i.accepted_at, i.revoked_at, i.created_at,
                       w.slug AS workspace_slug, w.name AS workspace_name
                FROM workspace_invites i
                JOIN workspaces w ON w.id = i.workspace_id
                WHERE i.token_hash = %(token_hash)s
                """,
                {"token_hash": token_hash},
            )
        return cur.fetchone()


def revoke_workspace_invite(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    invite_id: uuid.UUID,
    revoked_at: datetime,
) -> dict[str, Any] | None:
    """Mark a pending workspace invitation as revoked."""
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            UPDATE workspace_invites
            SET revoked_at = %(revoked_at)s
            WHERE workspace_id = %(workspace_id)s
              AND id = %(invite_id)s
              AND accepted_at IS NULL
              AND revoked_at IS NULL
            RETURNING workspace_id, id, email, role, invited_by,
                      expires_at, accepted_at, revoked_at, created_at
            """,
            {"workspace_id": workspace_id, "invite_id": invite_id, "revoked_at": revoked_at},
        )
        return cur.fetchone()


def mark_workspace_invite_accepted(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    invite_id: uuid.UUID,
    accepted_at: datetime,
) -> dict[str, Any] | None:
    """Stamp accepted_at on a pending workspace invitation atomically."""
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            UPDATE workspace_invites
            SET accepted_at = %(accepted_at)s
            WHERE workspace_id = %(workspace_id)s
              AND id = %(invite_id)s
              AND accepted_at IS NULL
              AND revoked_at IS NULL
            RETURNING workspace_id, id, email, role, invited_by,
                      expires_at, accepted_at, revoked_at, created_at
            """,
            {"workspace_id": workspace_id, "invite_id": invite_id, "accepted_at": accepted_at},
        )
        return cur.fetchone()


def create_user_mcp_token(  # noqa: PLR0913
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
    name: str,
    token_prefix: str,
    token_hash: str,
    expires_at: datetime | None,
) -> dict[str, Any]:
    """Persist a SHA-256-hashed per-user MCP personal access token row."""
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            INSERT INTO user_mcp_tokens (
                workspace_id, user_id, name, token_prefix, token_hash, expires_at
            )
            VALUES (
                %(workspace_id)s, %(user_id)s, %(name)s,
                %(token_prefix)s, %(token_hash)s, %(expires_at)s
            )
            RETURNING workspace_id, id, user_id, name, token_prefix,
                      last_used_at, expires_at, revoked_at, created_at
            """,
            {
                "workspace_id": workspace_id,
                "user_id": user_id,
                "name": name,
                "token_prefix": token_prefix,
                "token_hash": token_hash,
                "expires_at": expires_at,
            },
        )
        row = cur.fetchone()
        assert row is not None  # noqa: S101
        return row


def list_user_mcp_tokens(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
) -> list[dict[str, Any]]:
    """List per-user MCP tokens in a workspace without exposing token_hash."""
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            SELECT workspace_id, id, user_id, name, token_prefix,
                   last_used_at, expires_at, revoked_at, created_at
            FROM user_mcp_tokens
            WHERE workspace_id = %(workspace_id)s
              AND user_id = %(user_id)s
            ORDER BY created_at DESC
            """,
            {"workspace_id": workspace_id, "user_id": user_id},
        )
        return list(cur.fetchall())


def revoke_user_mcp_token(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    token_id: uuid.UUID,
    revoked_at: datetime,
    user_id: uuid.UUID | None = None,
) -> dict[str, Any] | None:
    """Revoke a per-user MCP token scoped to workspace (and optional user_id)."""
    with conn.cursor(row_factory=dict_row) as cur:
        if user_id is None:
            cur.execute(
                """
                UPDATE user_mcp_tokens
                SET revoked_at = %(revoked_at)s
                WHERE workspace_id = %(workspace_id)s
                  AND id = %(token_id)s
                  AND revoked_at IS NULL
                RETURNING workspace_id, id, user_id, name, token_prefix,
                          last_used_at, expires_at, revoked_at, created_at
                """,
                {
                    "workspace_id": workspace_id,
                    "token_id": token_id,
                    "revoked_at": revoked_at,
                },
            )
        else:
            cur.execute(
                """
                UPDATE user_mcp_tokens
                SET revoked_at = %(revoked_at)s
                WHERE workspace_id = %(workspace_id)s
                  AND id = %(token_id)s
                  AND user_id = %(user_id)s
                  AND revoked_at IS NULL
                RETURNING workspace_id, id, user_id, name, token_prefix,
                          last_used_at, expires_at, revoked_at, created_at
                """,
                {
                    "workspace_id": workspace_id,
                    "token_id": token_id,
                    "user_id": user_id,
                    "revoked_at": revoked_at,
                },
            )
        return cur.fetchone()


def get_active_user_mcp_token_by_hash(
    conn: psycopg.Connection[Any],
    *,
    token_hash: str,
    now: datetime,
) -> dict[str, Any] | None:
    """Look up an active, non-revoked PAT joined with user, membership, and workspace."""
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            SELECT t.id AS token_id, t.workspace_id, t.user_id,
                   u.email, m.role, w.config AS workspace_config
            FROM user_mcp_tokens t
            JOIN users u ON u.id = t.user_id
            JOIN memberships m ON m.workspace_id = t.workspace_id AND m.user_id = t.user_id
            JOIN workspaces w ON w.id = t.workspace_id
            WHERE t.token_hash = %(token_hash)s
              AND t.revoked_at IS NULL
              AND (t.expires_at IS NULL OR t.expires_at > %(now)s)
            """,
            {"token_hash": token_hash, "now": now},
        )
        return cur.fetchone()


def touch_user_mcp_token_last_used(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    token_id: uuid.UUID,
    last_used_at: datetime,
) -> None:
    """Update last_used_at timestamp for a workspace_id-scoped user MCP token."""
    with conn.cursor() as cur:
        cur.execute(
            """
            UPDATE user_mcp_tokens
            SET last_used_at = %(last_used_at)s
            WHERE workspace_id = %(workspace_id)s AND id = %(token_id)s
            """,
            {
                "workspace_id": workspace_id,
                "token_id": token_id,
                "last_used_at": last_used_at,
            },
        )


def create_oauth_client(  # noqa: PLR0913
    conn: psycopg.Connection[Any],
    *,
    client_id: str,
    client_secret_hash: str | None,
    client_name: str,
    redirect_uris: list[str],
    grant_types: list[str],
    response_types: list[str],
    token_endpoint_auth_method: str,
    scope: str | None,
    metadata: dict[str, Any],
) -> dict[str, Any]:
    """Persist a dynamically registered RFC 7591 OAuth 2.1 client."""
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            INSERT INTO mcp_oauth_clients (
                client_id, client_secret_hash, client_name, redirect_uris,
                grant_types, response_types, token_endpoint_auth_method, scope, metadata
            )
            VALUES (
                %(client_id)s, %(client_secret_hash)s, %(client_name)s,
                %(redirect_uris)s::jsonb, %(grant_types)s::jsonb, %(response_types)s::jsonb,
                %(token_endpoint_auth_method)s, %(scope)s, %(metadata)s::jsonb
            )
            RETURNING id, client_id, client_name, redirect_uris, grant_types,
                      response_types, token_endpoint_auth_method, scope, metadata, created_at
            """,
            {
                "client_id": client_id,
                "client_secret_hash": client_secret_hash,
                "client_name": client_name,
                "redirect_uris": json.dumps(redirect_uris),
                "grant_types": json.dumps(grant_types),
                "response_types": json.dumps(response_types),
                "token_endpoint_auth_method": token_endpoint_auth_method,
                "scope": scope,
                "metadata": json.dumps(metadata),
            },
        )
        row = cur.fetchone()
        assert row is not None  # noqa: S101
        return row


def get_oauth_client(
    conn: psycopg.Connection[Any],
    *,
    client_id: str,
) -> dict[str, Any] | None:
    """Look up a registered OAuth 2.1 client by client_id."""
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            SELECT id, client_id, client_secret_hash, client_name, redirect_uris,
                   grant_types, response_types, token_endpoint_auth_method,
                   scope, metadata, created_at
            FROM mcp_oauth_clients
            WHERE client_id = %(client_id)s
            """,
            {"client_id": client_id},
        )
        return cur.fetchone()


def create_pending_oauth_grant(  # noqa: PLR0913
    conn: psycopg.Connection[Any],
    *,
    pending_request_id: str,
    client_id: str,
    redirect_uri: str,
    code_challenge: str,
    state: str | None,
    scopes: list[str],
    resource: str | None,
    expires_at: datetime,
) -> dict[str, Any]:
    """Create a short-lived pending OAuth authorization request awaiting user consent."""
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            INSERT INTO mcp_oauth_grants (
                workspace_id, pending_request_id, client_id, redirect_uri,
                code_challenge, state, scopes, resource, code_expires_at
            )
            VALUES (
                NULL, %(pending_request_id)s, %(client_id)s, %(redirect_uri)s,
                %(code_challenge)s, %(state)s, %(scopes)s::jsonb, %(resource)s, %(expires_at)s
            )
            RETURNING workspace_id, id, pending_request_id, client_id, redirect_uri,
                      state, scopes, resource, code_expires_at, created_at
            """,
            {
                "pending_request_id": pending_request_id,
                "client_id": client_id,
                "redirect_uri": redirect_uri,
                "code_challenge": code_challenge,
                "state": state,
                "scopes": json.dumps(scopes),
                "resource": resource,
                "expires_at": expires_at,
            },
        )
        row = cur.fetchone()
        assert row is not None  # noqa: S101
        return row


def insert_user_session(
    conn: psycopg.Connection[Any],
    *,
    user_id: uuid.UUID,
    token_hash: str,
    expires_at: datetime,
) -> None:
    """Store a Studio session by the hash of its opaque cookie value (ADR-040)."""
    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO user_sessions (user_id, token_hash, expires_at)
            VALUES (%(user_id)s, %(token_hash)s, %(expires_at)s)
            """,
            {"user_id": user_id, "token_hash": token_hash, "expires_at": expires_at},
        )


def get_session_user(
    conn: psycopg.Connection[Any], *, token_hash: str, now: datetime
) -> dict[str, Any] | None:
    """Return the user of an active, unexpired Studio session."""
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            SELECT u.id AS user_id, u.email, u.ui_locale
            FROM user_sessions s
            JOIN users u ON u.id = s.user_id
            WHERE s.token_hash = %(token_hash)s
              AND s.revoked_at IS NULL
              AND s.expires_at > %(now)s
            """,
            {"token_hash": token_hash, "now": now},
        )
        return cur.fetchone()


def revoke_user_sessions(
    conn: psycopg.Connection[Any],
    *,
    now: datetime,
    token_hash: str | None = None,
    user_id: uuid.UUID | None = None,
) -> None:
    """End one session (by hash) or every session of a user."""
    with conn.cursor() as cur:
        cur.execute(
            """
            UPDATE user_sessions SET revoked_at = %(now)s
            WHERE revoked_at IS NULL
              AND (token_hash = %(token_hash)s OR user_id = %(user_id)s)
            """,
            {"now": now, "token_hash": token_hash, "user_id": user_id},
        )


def get_pending_oauth_request(
    conn: psycopg.Connection[Any],
    *,
    pending_request_id: str,
    now: datetime,
) -> dict[str, Any] | None:
    """Load the client name and redirect URI of a pending, unexpired OAuth request."""
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            SELECT c.client_name, g.redirect_uri
            FROM mcp_oauth_grants g
            JOIN mcp_oauth_clients c ON c.client_id = g.client_id
            WHERE g.pending_request_id = %(pending_request_id)s
              AND g.workspace_id IS NULL
              AND g.revoked_at IS NULL
              AND g.code_expires_at > %(now)s
            """,
            {"pending_request_id": pending_request_id, "now": now},
        )
        return cur.fetchone()


def approve_pending_oauth_grant(  # noqa: PLR0913
    conn: psycopg.Connection[Any],
    *,
    pending_request_id: str,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
    auth_code_hash: str,
    code_expires_at: datetime,
    now: datetime,
) -> dict[str, Any] | None:
    """Bind a pending OAuth request to an authenticated user/workspace and issue a code."""
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            UPDATE mcp_oauth_grants
            SET workspace_id = %(workspace_id)s,
                user_id = %(user_id)s,
                auth_code_hash = %(auth_code_hash)s,
                code_expires_at = %(code_expires_at)s,
                pending_request_id = NULL
            WHERE pending_request_id = %(pending_request_id)s
              AND revoked_at IS NULL
              AND code_expires_at > %(now)s
            RETURNING workspace_id, id, client_id, user_id, redirect_uri, state
            """,
            {
                "pending_request_id": pending_request_id,
                "workspace_id": workspace_id,
                "user_id": user_id,
                "auth_code_hash": auth_code_hash,
                "code_expires_at": code_expires_at,
                "now": now,
            },
        )
        return cur.fetchone()


def get_oauth_grant_by_code_hash(
    conn: psycopg.Connection[Any],
    *,
    client_id: str,
    auth_code_hash: str,
    now: datetime,
) -> dict[str, Any] | None:
    """Load an unused, unexpired OAuth authorization code grant."""
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            SELECT workspace_id, id, client_id, user_id, redirect_uri,
                   code_challenge, scopes, resource, code_expires_at
            FROM mcp_oauth_grants
            WHERE client_id = %(client_id)s
              AND auth_code_hash = %(auth_code_hash)s
              AND code_used_at IS NULL
              AND revoked_at IS NULL
              AND code_expires_at > %(now)s
            """,
            {"client_id": client_id, "auth_code_hash": auth_code_hash, "now": now},
        )
        return cur.fetchone()


def exchange_oauth_code_for_tokens(  # noqa: PLR0913
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    grant_id: uuid.UUID,
    access_token_hash: str,
    access_expires_at: datetime,
    refresh_token_hash: str,
    refresh_expires_at: datetime,
    now: datetime,
) -> dict[str, Any] | None:
    """Atomically mark authorization code used and store hashed access + refresh tokens."""
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            UPDATE mcp_oauth_grants
            SET code_used_at = %(now)s,
                access_token_hash = %(access_token_hash)s,
                access_expires_at = %(access_expires_at)s,
                refresh_token_hash = %(refresh_token_hash)s,
                refresh_expires_at = %(refresh_expires_at)s
            WHERE workspace_id = %(workspace_id)s
              AND id = %(grant_id)s
              AND code_used_at IS NULL
              AND revoked_at IS NULL
            RETURNING workspace_id, id, user_id, scopes
            """,
            {
                "workspace_id": workspace_id,
                "grant_id": grant_id,
                "access_token_hash": access_token_hash,
                "access_expires_at": access_expires_at,
                "refresh_token_hash": refresh_token_hash,
                "refresh_expires_at": refresh_expires_at,
                "now": now,
            },
        )
        return cur.fetchone()


def get_oauth_grant_by_refresh_hash(
    conn: psycopg.Connection[Any],
    *,
    client_id: str,
    refresh_token_hash: str,
    now: datetime,
) -> dict[str, Any] | None:
    """Load an active OAuth grant by its hashed refresh token."""
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            SELECT workspace_id, id, client_id, user_id, scopes, refresh_expires_at
            FROM mcp_oauth_grants
            WHERE client_id = %(client_id)s
              AND refresh_token_hash = %(refresh_token_hash)s
              AND revoked_at IS NULL
              AND refresh_expires_at > %(now)s
            """,
            {"client_id": client_id, "refresh_token_hash": refresh_token_hash, "now": now},
        )
        return cur.fetchone()


def rotate_oauth_tokens(  # noqa: PLR0913
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    grant_id: uuid.UUID,
    old_refresh_hash: str,
    access_token_hash: str,
    access_expires_at: datetime,
    refresh_token_hash: str,
    refresh_expires_at: datetime,
) -> dict[str, Any] | None:
    """Atomically rotate OAuth access and refresh tokens on refresh grant."""
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            UPDATE mcp_oauth_grants
            SET access_token_hash = %(access_token_hash)s,
                access_expires_at = %(access_expires_at)s,
                refresh_token_hash = %(refresh_token_hash)s,
                refresh_expires_at = %(refresh_expires_at)s,
                previous_refresh_hash = %(old_refresh_hash)s
            WHERE workspace_id = %(workspace_id)s
              AND id = %(grant_id)s
              AND refresh_token_hash = %(old_refresh_hash)s
              AND revoked_at IS NULL
            RETURNING workspace_id, id, user_id, scopes
            """,
            {
                "workspace_id": workspace_id,
                "grant_id": grant_id,
                "old_refresh_hash": old_refresh_hash,
                "access_token_hash": access_token_hash,
                "access_expires_at": access_expires_at,
                "refresh_token_hash": refresh_token_hash,
                "refresh_expires_at": refresh_expires_at,
            },
        )
        return cur.fetchone()


def get_active_oauth_access_token(
    conn: psycopg.Connection[Any],
    *,
    access_token_hash: str,
    now: datetime,
) -> dict[str, Any] | None:
    """Look up an active OAuth access token joined with user, membership, and workspace."""
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            SELECT g.workspace_id, g.id AS grant_id, g.client_id, g.user_id,
                   g.scopes, g.access_expires_at, u.email, m.role,
                   w.config AS workspace_config
            FROM mcp_oauth_grants g
            JOIN users u ON u.id = g.user_id
            JOIN memberships m ON m.workspace_id = g.workspace_id AND m.user_id = g.user_id
            JOIN workspaces w ON w.id = g.workspace_id
            WHERE g.access_token_hash = %(access_token_hash)s
              AND g.revoked_at IS NULL
              AND g.access_expires_at > %(now)s
            """,
            {"access_token_hash": access_token_hash, "now": now},
        )
        return cur.fetchone()


def revoke_oauth_grant_by_token_hash(
    conn: psycopg.Connection[Any],
    *,
    token_hash: str,
    revoked_at: datetime,
) -> dict[str, Any] | None:
    """Revoke an OAuth grant by its access, refresh, or last rotated refresh token hash."""
    # ponytail: previous_refresh_hash has no index; add one if grants grow large.
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            UPDATE mcp_oauth_grants
            SET revoked_at = %(revoked_at)s
            WHERE %(token_hash)s IN (access_token_hash, refresh_token_hash, previous_refresh_hash)
              AND revoked_at IS NULL
            RETURNING workspace_id, id, user_id
            """,
            {"token_hash": token_hash, "revoked_at": revoked_at},
        )
        return cur.fetchone()


def create_source(  # noqa: PLR0913
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID | None,
    industry_pack: str,
    name: str,
    domain: str,
    url: str,
    feed_url: str | None,
    fetch_mode: str,
    tier: int,
    role: str,
    locales: list[str],
    topics: list[str],
    enabled: bool = True,
    last_fetch_ok: bool | None = None,
    last_fetched_at: datetime | None = None,
    added_by: uuid.UUID | None = None,
) -> dict[str, Any]:
    """Create a new source scoped to a workspace (or NULL for shared pack sources)."""
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            INSERT INTO sources (
                workspace_id, industry_pack, name, domain, url, feed_url,
                fetch_mode, tier, role, locales, topics, enabled,
                last_fetch_ok, last_fetched_at, added_by
            )
            VALUES (
                %(workspace_id)s, %(industry_pack)s, %(name)s, %(domain)s,
                %(url)s, %(feed_url)s, %(fetch_mode)s, %(tier)s, %(role)s,
                %(locales)s, %(topics)s, %(enabled)s, %(last_fetch_ok)s,
                %(last_fetched_at)s, %(added_by)s
            )
            RETURNING id, workspace_id, industry_pack, name, domain, url,
                      feed_url, fetch_mode, tier, role, locales, topics,
                      enabled, last_fetch_ok, last_fetched_at, added_by, created_at
            """,
            {
                "workspace_id": workspace_id,
                "industry_pack": industry_pack,
                "name": name,
                "domain": domain,
                "url": url,
                "feed_url": feed_url,
                "fetch_mode": fetch_mode,
                "tier": tier,
                "role": role,
                "locales": locales,
                "topics": topics,
                "enabled": enabled,
                "last_fetch_ok": last_fetch_ok,
                "last_fetched_at": last_fetched_at,
                "added_by": added_by,
            },
        )
        row = cur.fetchone()
        if row is None:
            msg = "Failed to insert source"
            raise RuntimeError(msg)
        return row


def update_source(  # noqa: PLR0913
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    source_id: uuid.UUID,
    name: str,
    domain: str,
    url: str,
    feed_url: str | None,
    fetch_mode: str,
    tier: int,
    role: str,
    locales: list[str],
    topics: list[str],
    enabled: bool,
    last_fetch_ok: bool | None = None,
    last_fetched_at: datetime | None = None,
) -> dict[str, Any] | None:
    """Modify a source that the workspace owns; a shared source never matches."""
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            UPDATE sources
            SET name = %(name)s,
                domain = %(domain)s,
                url = %(url)s,
                feed_url = %(feed_url)s,
                fetch_mode = %(fetch_mode)s,
                tier = %(tier)s,
                role = %(role)s,
                locales = %(locales)s,
                topics = %(topics)s,
                enabled = %(enabled)s,
                last_fetch_ok = COALESCE(%(last_fetch_ok)s, last_fetch_ok),
                last_fetched_at = COALESCE(%(last_fetched_at)s, last_fetched_at)
            WHERE id = %(source_id)s
              AND workspace_id = %(workspace_id)s
            RETURNING id, workspace_id, industry_pack, name, domain, url,
                      feed_url, fetch_mode, tier, role, locales, topics,
                      enabled, last_fetch_ok, last_fetched_at, added_by, created_at
            """,
            {
                "workspace_id": workspace_id,
                "source_id": source_id,
                "name": name,
                "domain": domain,
                "url": url,
                "feed_url": feed_url,
                "fetch_mode": fetch_mode,
                "tier": tier,
                "role": role,
                "locales": locales,
                "topics": topics,
                "enabled": enabled,
                "last_fetch_ok": last_fetch_ok,
                "last_fetched_at": last_fetched_at,
            },
        )
        return cur.fetchone()


def set_shared_source_enabled(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    source_id: uuid.UUID,
    enabled: bool,
    updated_by: uuid.UUID,
) -> dict[str, Any] | None:
    """Switch a shared source of the workspace's pack for that workspace only.

    The shared row does not change. Returns None when the pack of the workspace has no such source.
    """
    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO workspace_source_overrides (workspace_id, source_id, enabled, updated_by)
            SELECT w.id, s.id, %(enabled)s, %(updated_by)s
            FROM sources s
            JOIN workspaces w ON w.id = %(workspace_id)s AND w.industry_pack = s.industry_pack
            WHERE s.id = %(source_id)s
              AND s.workspace_id IS NULL
            ON CONFLICT (workspace_id, source_id) DO UPDATE
            SET enabled = EXCLUDED.enabled,
                updated_by = EXCLUDED.updated_by,
                updated_at = now()
            """,
            {
                "workspace_id": workspace_id,
                "source_id": source_id,
                "enabled": enabled,
                "updated_by": updated_by,
            },
        )
        if cur.rowcount == 0:
            return None
    return get_source(conn, workspace_id=workspace_id, source_id=source_id)


def get_source(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID | None,
    source_id: uuid.UUID,
) -> dict[str, Any] | None:
    """Retrieve a source by ID within a workspace or shared pack scope.

    `enabled` is the workspace's own choice for a shared source, if it made one.
    """
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            SELECT s.id, s.workspace_id, s.industry_pack, s.name, s.domain, s.url,
                   s.feed_url, s.fetch_mode, s.tier, s.role, s.locales, s.topics,
                   COALESCE(o.enabled, s.enabled) AS enabled,
                   s.last_fetch_ok, s.last_fetched_at, s.added_by, s.created_at
            FROM sources s
            LEFT JOIN workspace_source_overrides o
              ON o.workspace_id = %(workspace_id)s AND o.source_id = s.id
             AND s.workspace_id IS NULL
            WHERE s.id = %(source_id)s
              AND (s.workspace_id = %(workspace_id)s OR s.workspace_id IS NULL)
            """,
            {"workspace_id": workspace_id, "source_id": source_id},
        )
        return cur.fetchone()


def lock_source(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    source_id: uuid.UUID,
) -> None:
    """Lock a source for one workspace until the caller's transaction ends.

    Only a row that the workspace owns is locked. The advisory lock covers a shared source, whose
    row other workspaces use too: its switches in one workspace wait for each other.
    """
    conn.execute(
        "SELECT pg_advisory_xact_lock(hashtextextended("
        "'macy.sources:' || %(workspace_id)s::text || ':' || %(source_id)s::text, 0))",
        {"workspace_id": workspace_id, "source_id": source_id},
    )
    conn.execute(
        """
        SELECT 1 FROM sources
        WHERE id = %(source_id)s
          AND workspace_id = %(workspace_id)s
        FOR NO KEY UPDATE
        """,
        {"workspace_id": workspace_id, "source_id": source_id},
    )


def list_sources(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID | None,
    industry_pack: str | None = None,
    include_shared: bool = True,
) -> list[dict[str, Any]]:
    """List workspace sources and optionally shared industry-pack sources.

    `enabled` is the workspace's own choice for a shared source, if it made one.
    """
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            SELECT s.id, s.workspace_id, s.industry_pack, s.name, s.domain, s.url,
                   s.feed_url, s.fetch_mode, s.tier, s.role, s.locales, s.topics,
                   COALESCE(o.enabled, s.enabled) AS enabled,
                   s.last_fetch_ok, s.last_fetched_at, s.added_by, s.created_at
            FROM sources s
            LEFT JOIN workspace_source_overrides o
              ON o.workspace_id = %(workspace_id)s AND o.source_id = s.id
             AND s.workspace_id IS NULL
            WHERE (
                (%(workspace_id)s::uuid IS NOT NULL AND s.workspace_id = %(workspace_id)s)
                OR (
                    %(include_shared)s
                    AND s.workspace_id IS NULL
                    AND (%(industry_pack)s::text IS NULL OR s.industry_pack = %(industry_pack)s)
                )
            )
            ORDER BY s.tier ASC, s.name ASC
            """,
            {
                "workspace_id": workspace_id,
                "industry_pack": industry_pack,
                "include_shared": include_shared,
            },
        )
        return list(cur.fetchall())


def upsert_pack_source(  # noqa: PLR0913
    conn: psycopg.Connection[Any],
    *,
    industry_pack: str,
    name: str,
    domain: str,
    url: str,
    feed_url: str | None,
    fetch_mode: str,
    tier: int,
    role: str,
    locales: list[str],
    topics: list[str],
    enabled: bool = True,
) -> dict[str, Any]:
    """Idempotently insert or update a shared pack source (workspace_id IS NULL)."""
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            INSERT INTO sources (
                workspace_id, industry_pack, name, domain, url, feed_url,
                fetch_mode, tier, role, locales, topics, enabled
            )
            VALUES (
                NULL, %(industry_pack)s, %(name)s, %(domain)s, %(url)s,
                %(feed_url)s, %(fetch_mode)s, %(tier)s, %(role)s,
                %(locales)s, %(topics)s, %(enabled)s
            )
            ON CONFLICT (industry_pack, domain) WHERE workspace_id IS NULL DO UPDATE
            SET name = EXCLUDED.name,
                url = EXCLUDED.url,
                feed_url = EXCLUDED.feed_url,
                fetch_mode = EXCLUDED.fetch_mode,
                tier = EXCLUDED.tier,
                role = EXCLUDED.role,
                locales = EXCLUDED.locales,
                topics = EXCLUDED.topics,
                enabled = EXCLUDED.enabled
            RETURNING id, workspace_id, industry_pack, name, domain, url,
                      feed_url, fetch_mode, tier, role, locales, topics,
                      enabled, last_fetch_ok, last_fetched_at, added_by, created_at
            """,
            {
                "industry_pack": industry_pack,
                "name": name,
                "domain": domain,
                "url": url,
                "feed_url": feed_url,
                "fetch_mode": fetch_mode,
                "tier": tier,
                "role": role,
                "locales": locales,
                "topics": topics,
                "enabled": enabled,
            },
        )
        row = cur.fetchone()
        if row is None:
            msg = f"Failed to upsert shared source {domain}"
            raise RuntimeError(msg)
        return row


def list_document_addresses(
    conn: psycopg.Connection[Any], *, workspace_id: uuid.UUID
) -> list[dict[str, Any]]:
    """Each document of a workspace with what a clean-up compares, oldest first, locked."""
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            SELECT id, url, canonical_url, title, fetch_status, date_status, published_at,
                   extracted_text, meta, source_id, content_hash, fetched_at
            FROM documents
            WHERE workspace_id = %(workspace_id)s
            ORDER BY fetched_at, id
            FOR UPDATE
            """,
            {"workspace_id": workspace_id},
        )
        return cur.fetchall()


def list_records_of_document(
    conn: psycopg.Connection[Any], *, workspace_id: uuid.UUID, document_id: uuid.UUID
) -> list[dict[str, Any]]:
    """Research records of a document; `has_idea` when an idea came from the record."""
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            SELECT rr.id, rr.run_id, rr.status, rr.payload, EXISTS (
                SELECT 1 FROM opportunities o
                WHERE o.workspace_id = rr.workspace_id AND o.record_id = rr.id
            ) AS has_idea
            FROM research_records rr
            WHERE rr.workspace_id = %(workspace_id)s AND rr.document_id = %(document_id)s
            """,
            {"workspace_id": workspace_id, "document_id": document_id},
        )
        return cur.fetchall()


def move_research_record(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    record_id: uuid.UUID,
    document_id: uuid.UUID,
) -> None:
    """Point a research record at another document of the workspace."""
    conn.execute(
        "UPDATE research_records SET document_id = %(document_id)s "
        "WHERE workspace_id = %(workspace_id)s AND id = %(record_id)s",
        {"workspace_id": workspace_id, "record_id": record_id, "document_id": document_id},
    )


def merge_research_record(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    record_id: uuid.UUID,
    into_id: uuid.UUID,
) -> None:
    """Move the ideas and duplicates of a record to another one of its run, then delete it."""
    params = {"workspace_id": workspace_id, "record_id": record_id, "into_id": into_id}
    for statement in (
        "UPDATE opportunities SET record_id = %(into_id)s "
        "WHERE workspace_id = %(workspace_id)s AND record_id = %(record_id)s",
        # The record that stays cannot be a duplicate of the one that goes.
        "UPDATE research_records SET duplicate_of = NULL, status = 'extracted' "
        "WHERE workspace_id = %(workspace_id)s AND id = %(into_id)s "
        "AND duplicate_of = %(record_id)s",
        "UPDATE research_records SET duplicate_of = %(into_id)s "
        "WHERE workspace_id = %(workspace_id)s AND duplicate_of = %(record_id)s",
        "DELETE FROM research_records WHERE workspace_id = %(workspace_id)s AND id = %(record_id)s",
    ):
        conn.execute(statement, params)


def replace_document(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    document_id: uuid.UUID,
    into_id: uuid.UUID,
) -> None:
    """Move the citations of a document to another one, then delete it.

    Move its research records first. Briefs and drafts hold document ids inside their payload.
    """
    params = {
        "workspace_id": workspace_id,
        "document_id": document_id,
        "into_id": into_id,
        "old": str(document_id),
        "new": str(into_id),
    }
    for statement in (
        "UPDATE draft_claims SET document_id = %(into_id)s "
        "WHERE workspace_id = %(workspace_id)s AND document_id = %(document_id)s",
        "UPDATE briefs SET payload = replace(payload::text, %(old)s, %(new)s)::jsonb "
        "WHERE workspace_id = %(workspace_id)s AND strpos(payload::text, %(old)s) > 0",
        "UPDATE drafts SET payload = replace(payload::text, %(old)s, %(new)s)::jsonb "
        "WHERE workspace_id = %(workspace_id)s AND strpos(payload::text, %(old)s) > 0",
        "DELETE FROM documents WHERE workspace_id = %(workspace_id)s AND id = %(document_id)s",
    ):
        conn.execute(statement, params)


def set_document_address(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    document_id: uuid.UUID,
    canonical_url: str,
) -> None:
    """Change the canonical address of a document."""
    conn.execute(
        "UPDATE documents SET canonical_url = %(canonical_url)s "
        "WHERE workspace_id = %(workspace_id)s AND id = %(document_id)s",
        {"workspace_id": workspace_id, "document_id": document_id, "canonical_url": canonical_url},
    )


def set_document_marks(  # noqa: PLR0913
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    document_id: uuid.UUID,
    fetch_status: str,
    date_status: str,
    published_at: datetime | None,
) -> None:
    """Change what a document says about its fetch and its date; the fetch time stays."""
    conn.execute(
        "UPDATE documents SET fetch_status = %(fetch_status)s, date_status = %(date_status)s, "
        "published_at = %(published_at)s "
        "WHERE workspace_id = %(workspace_id)s AND id = %(document_id)s",
        {
            "workspace_id": workspace_id,
            "document_id": document_id,
            "fetch_status": fetch_status,
            "date_status": date_status,
            "published_at": published_at,
        },
    )


def upsert_document(  # noqa: PLR0913
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    url: str,
    canonical_url: str,
    title: str,
    date_status: str,
    fetch_status: str,
    source_id: uuid.UUID | None = None,
    content_hash: bytes | None = None,
    lang: str | None = None,
    published_at: datetime | None = None,
    http_status: int | None = None,
    extracted_text: str | None = None,
    meta: dict[str, Any] | None = None,
    keep_existing: bool = False,
) -> dict[str, Any]:
    """Upsert a document once per (workspace_id, canonical_url).

    With keep_existing, a stored document is returned unchanged with kept_existing=True (#295).
    """
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            INSERT INTO documents (
                workspace_id, source_id, url, canonical_url, content_hash,
                title, lang, published_at, date_status, fetch_status,
                http_status, extracted_text, meta, fetched_at
            )
            VALUES (
                %(workspace_id)s, %(source_id)s, %(url)s, %(canonical_url)s,
                %(content_hash)s, %(title)s, %(lang)s, %(published_at)s,
                %(date_status)s, %(fetch_status)s, %(http_status)s,
                %(extracted_text)s, %(meta)s, now()
            )
            ON CONFLICT (workspace_id, canonical_url) DO UPDATE
            SET source_id = COALESCE(EXCLUDED.source_id, documents.source_id),
                url = EXCLUDED.url,
                content_hash = COALESCE(EXCLUDED.content_hash, documents.content_hash),
                title = EXCLUDED.title,
                lang = COALESCE(EXCLUDED.lang, documents.lang),
                published_at = COALESCE(EXCLUDED.published_at, documents.published_at),
                date_status = EXCLUDED.date_status,
                fetch_status = EXCLUDED.fetch_status,
                http_status = COALESCE(EXCLUDED.http_status, documents.http_status),
                extracted_text = COALESCE(EXCLUDED.extracted_text, documents.extracted_text),
                meta = EXCLUDED.meta,
                fetched_at = now()
            WHERE NOT %(keep_existing)s
            RETURNING workspace_id, id, source_id, url, canonical_url, content_hash,
                      title, lang, published_at, date_status, fetch_status,
                      http_status, extracted_text, text_purged_at, meta, fetched_at
            """,
            {
                "workspace_id": workspace_id,
                "source_id": source_id,
                "url": url,
                "canonical_url": canonical_url,
                "content_hash": content_hash,
                "title": title,
                "lang": lang,
                "published_at": published_at,
                "date_status": date_status,
                "fetch_status": fetch_status,
                "http_status": http_status,
                "extracted_text": extracted_text,
                "meta": Jsonb(meta or {}),
                "keep_existing": keep_existing,
            },
        )
        row = cur.fetchone()
        if row is None and keep_existing:
            kept = get_document_by_canonical_url(
                conn, workspace_id=workspace_id, canonical_url=canonical_url
            )
            if kept is not None:
                return {**kept, "kept_existing": True}
        if row is None:
            msg = f"Failed to upsert document in workspace {workspace_id}"
            raise RuntimeError(msg)
        return row


def get_document_by_canonical_url(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    canonical_url: str,
) -> dict[str, Any] | None:
    """Retrieve a document by canonical_url within a workspace."""
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            SELECT workspace_id, id, source_id, url, canonical_url, content_hash,
                   title, lang, published_at, date_status, fetch_status,
                   http_status, extracted_text, text_purged_at, meta, fetched_at
            FROM documents
            WHERE workspace_id = %(workspace_id)s AND canonical_url = %(canonical_url)s
            """,
            {"workspace_id": workspace_id, "canonical_url": canonical_url},
        )
        return cur.fetchone()


def get_document(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    document_id: uuid.UUID,
) -> dict[str, Any] | None:
    """Retrieve a document by ID within a workspace."""
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            SELECT workspace_id, id, source_id, url, canonical_url, content_hash,
                   title, lang, published_at, date_status, fetch_status,
                   http_status, extracted_text, text_purged_at, meta, fetched_at
            FROM documents
            WHERE workspace_id = %(workspace_id)s AND id = %(document_id)s
            """,
            {"workspace_id": workspace_id, "document_id": document_id},
        )
        return cur.fetchone()


def upsert_research_record(  # noqa: PLR0913
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    run_id: uuid.UUID,
    document_id: uuid.UUID,
    status: str,
    schema_version: int,
    payload: dict[str, Any],
    duplicate_of: uuid.UUID | None = None,
    keep_existing: bool = False,
) -> dict[str, Any]:
    """Upsert a research_record for (run_id, document_id) within a workspace.

    With keep_existing, a stored record is returned unchanged with kept_existing=True (#295).
    """
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            INSERT INTO research_records (
                workspace_id, run_id, document_id, duplicate_of,
                status, schema_version, payload
            )
            VALUES (
                %(workspace_id)s, %(run_id)s, %(document_id)s, %(duplicate_of)s,
                %(status)s, %(schema_version)s, %(payload)s
            )
            ON CONFLICT (run_id, document_id) DO UPDATE
            SET duplicate_of = EXCLUDED.duplicate_of,
                status = EXCLUDED.status,
                schema_version = EXCLUDED.schema_version,
                payload = EXCLUDED.payload
            WHERE research_records.workspace_id = %(workspace_id)s AND NOT %(keep_existing)s
            RETURNING workspace_id, id, run_id, document_id, duplicate_of,
                      status, schema_version, payload, created_at
            """,
            {
                "workspace_id": workspace_id,
                "run_id": run_id,
                "document_id": document_id,
                "duplicate_of": duplicate_of,
                "status": status,
                "schema_version": schema_version,
                "payload": Jsonb(payload),
                "keep_existing": keep_existing,
            },
        )
        row = cur.fetchone()
        if row is None and keep_existing:
            cur.execute(
                """
                SELECT workspace_id, id, run_id, document_id, duplicate_of,
                       status, schema_version, payload, created_at, TRUE AS kept_existing
                FROM research_records
                WHERE workspace_id = %(workspace_id)s AND run_id = %(run_id)s
                  AND document_id = %(document_id)s
                """,
                {"workspace_id": workspace_id, "run_id": run_id, "document_id": document_id},
            )
            row = cur.fetchone()
        if row is None:
            msg = f"Failed to upsert research record for document {document_id}"
            raise RuntimeError(msg)
        return row


def list_research_records(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    run_id: uuid.UUID | None = None,
    status: str | None = None,
) -> list[dict[str, Any]]:
    """List research records for a workspace, optionally filtered by run_id and status."""
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            SELECT workspace_id, id, run_id, document_id, duplicate_of,
                   status, schema_version, payload, created_at
            FROM research_records
            WHERE workspace_id = %(workspace_id)s
              AND (%(run_id)s::uuid IS NULL OR run_id = %(run_id)s)
              AND (%(status)s::text IS NULL OR status = %(status)s)
            ORDER BY created_at ASC
            """,
            {
                "workspace_id": workspace_id,
                "run_id": run_id,
                "status": status,
            },
        )
        return list(cur.fetchall())


def find_earlier_near_duplicate_record(  # noqa: PLR0913
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    record_id: uuid.UUID,
    threshold: float = 0.6,
    window_days: int = 14,
) -> dict[str, Any] | None:
    """Find earlier research record within window_days having similarity >= threshold."""
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            SELECT prev_rr.id AS duplicate_of,
                   prev_d.title AS matched_title,
                   similarity(curr_d.title, prev_d.title) AS similarity
            FROM research_records curr_rr
            JOIN documents curr_d
              ON curr_d.workspace_id = curr_rr.workspace_id
             AND curr_d.id = curr_rr.document_id
            JOIN research_records prev_rr
              ON prev_rr.workspace_id = curr_rr.workspace_id
            JOIN documents prev_d
              ON prev_d.workspace_id = prev_rr.workspace_id
             AND prev_d.id = prev_rr.document_id
            WHERE curr_rr.workspace_id = %(workspace_id)s
              AND curr_rr.id = %(record_id)s
              AND prev_rr.id <> curr_rr.id
              AND prev_rr.status <> 'duplicate'
              AND (
                  prev_rr.created_at < curr_rr.created_at
                  OR (prev_rr.created_at = curr_rr.created_at AND prev_rr.id < curr_rr.id)
              )
              AND ABS(
                  EXTRACT(EPOCH FROM (
                      COALESCE(curr_d.published_at, curr_rr.created_at) -
                      COALESCE(prev_d.published_at, prev_rr.created_at)
                  ))
              ) <= (%(window_days)s * 86400)
              AND similarity(curr_d.title, prev_d.title) >= %(threshold)s
            ORDER BY similarity DESC, prev_rr.created_at ASC
            LIMIT 1
            """,
            {
                "workspace_id": workspace_id,
                "record_id": record_id,
                "threshold": threshold,
                "window_days": window_days,
            },
        )
        return cur.fetchone()


def mark_research_record_duplicate(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    record_id: uuid.UUID,
    duplicate_of: uuid.UUID,
) -> dict[str, Any] | None:
    """Mark a research record as duplicate pointing to duplicate_of within a workspace."""
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            UPDATE research_records
            SET status = 'duplicate',
                duplicate_of = %(duplicate_of)s
            WHERE workspace_id = %(workspace_id)s
              AND id = %(record_id)s
            RETURNING workspace_id, id, run_id, document_id, duplicate_of,
                      status, schema_version, payload, created_at
            """,
            {
                "workspace_id": workspace_id,
                "record_id": record_id,
                "duplicate_of": duplicate_of,
            },
        )
        return cur.fetchone()


def get_research_record(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    record_id: uuid.UUID,
) -> dict[str, Any] | None:
    """Retrieve a single research record by ID within a workspace."""
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            SELECT workspace_id, id, run_id, document_id, duplicate_of,
                   status, schema_version, payload, created_at
            FROM research_records
            WHERE workspace_id = %(workspace_id)s
              AND id = %(record_id)s
            """,
            {"workspace_id": workspace_id, "record_id": record_id},
        )
        return cur.fetchone()


def get_research_record_workspace_id(
    conn: psycopg.Connection[Any],
    *,
    record_id: uuid.UUID,
) -> uuid.UUID | None:
    """Find workspace_id for a research record ID."""
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT workspace_id
            FROM research_records
            WHERE id = %(record_id)s
              AND workspace_id IS NOT NULL
            LIMIT 1
            """,
            {"record_id": record_id},
        )
        row = cur.fetchone()
        return uuid.UUID(str(row[0])) if row else None


def get_run_workspace_id(
    conn: psycopg.Connection[Any],
    *,
    run_id: uuid.UUID,
) -> uuid.UUID | None:
    """Find workspace_id for a run ID."""
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT workspace_id
            FROM runs
            WHERE id = %(run_id)s
              AND workspace_id IS NOT NULL
            LIMIT 1
            """,
            {"run_id": run_id},
        )
        row = cur.fetchone()
        return uuid.UUID(str(row[0])) if row else None


def upsert_opportunity(  # noqa: PLR0913
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    run_id: uuid.UUID,
    record_id: uuid.UUID,
    scores: dict[str, Any],
    total: Decimal | float,
    angle: str,
    funnel_stage: str,
    confidence: str,
    rank: int | None = None,
    status: str = "scored",
    decided_by: uuid.UUID | None = None,
    decided_at: datetime | None = None,
    decision_note: str | None = None,
) -> dict[str, Any]:
    """Upsert an opportunity for (run_id, record_id) within a workspace (DATA-MODEL §8)."""
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            INSERT INTO opportunities (
                workspace_id, run_id, record_id, scores, total,
                rank, funnel_stage, confidence, angle, status,
                decided_by, decided_at, decision_note
            )
            VALUES (
                %(workspace_id)s, %(run_id)s, %(record_id)s, %(scores)s, %(total)s,
                %(rank)s, %(funnel_stage)s, %(confidence)s, %(angle)s, %(status)s,
                %(decided_by)s, %(decided_at)s, %(decision_note)s
            )
            ON CONFLICT (run_id, record_id) DO UPDATE
            SET scores = EXCLUDED.scores,
                total = EXCLUDED.total,
                rank = EXCLUDED.rank,
                funnel_stage = EXCLUDED.funnel_stage,
                confidence = EXCLUDED.confidence,
                angle = EXCLUDED.angle,
                status = EXCLUDED.status,
                decided_by = EXCLUDED.decided_by,
                decided_at = EXCLUDED.decided_at,
                decision_note = EXCLUDED.decision_note
            WHERE opportunities.workspace_id = %(workspace_id)s
              AND opportunities.status = 'scored'
            RETURNING workspace_id, id, run_id, record_id, scores, total,
                      rank, funnel_stage, confidence, angle, status,
                      decided_by, decided_at, decision_note, created_at
            """,
            {
                "workspace_id": workspace_id,
                "run_id": run_id,
                "record_id": record_id,
                "scores": Jsonb(scores),
                "total": total,
                "rank": rank,
                "funnel_stage": funnel_stage.lower(),
                "confidence": confidence.lower(),
                "angle": angle,
                "status": status,
                "decided_by": decided_by,
                "decided_at": decided_at,
                "decision_note": decision_note,
            },
        )
        row = cur.fetchone()
        if row is None:  # a decided idea keeps its Gate 1 decision (ADR-013)
            cur.execute(
                """
                SELECT workspace_id, id, run_id, record_id, scores, total,
                       rank, funnel_stage, confidence, angle, status,
                       decided_by, decided_at, decision_note, created_at
                FROM opportunities
                WHERE workspace_id = %s AND run_id = %s AND record_id = %s
                """,
                (workspace_id, run_id, record_id),
            )
            row = cur.fetchone()
        if row is None:
            msg = f"Failed to upsert opportunity for record {record_id}"
            raise RuntimeError(msg)
        return row


def get_opportunity(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    opportunity_id: uuid.UUID,
) -> dict[str, Any] | None:
    """Retrieve an opportunity by ID within a workspace."""
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            SELECT workspace_id, id, run_id, record_id, scores, total,
                   rank, funnel_stage, confidence, angle, status,
                   decided_by, decided_at, decision_note, created_at
            FROM opportunities
            WHERE workspace_id = %(workspace_id)s AND id = %(opportunity_id)s
            """,
            {"workspace_id": workspace_id, "opportunity_id": opportunity_id},
        )
        return cur.fetchone()


def list_opportunities(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    run_id: uuid.UUID | None = None,
    status: str | None = None,
) -> list[dict[str, Any]]:
    """List opportunities for a workspace, optionally filtered by run_id and status."""
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            SELECT workspace_id, id, run_id, record_id, scores, total,
                   rank, funnel_stage, confidence, angle, status,
                   decided_by, decided_at, decision_note, created_at
            FROM opportunities
            WHERE workspace_id = %(workspace_id)s
              AND (%(run_id)s::uuid IS NULL OR run_id = %(run_id)s)
              AND (%(status)s::text IS NULL OR status = %(status)s)
            ORDER BY total DESC, created_at ASC
            """,
            {
                "workspace_id": workspace_id,
                "run_id": run_id,
                "status": status,
            },
        )
        return list(cur.fetchall())


def update_opportunity_rank(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    opportunity_id: uuid.UUID,
    rank: int,
) -> dict[str, Any] | None:
    """Set position rank for an opportunity."""
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            UPDATE opportunities
            SET rank = %(rank)s
            WHERE workspace_id = %(workspace_id)s AND id = %(opportunity_id)s
            RETURNING workspace_id, id, run_id, record_id, scores, total,
                      rank, funnel_stage, confidence, angle, status,
                      decided_by, decided_at, decision_note, created_at
            """,
            {"workspace_id": workspace_id, "opportunity_id": opportunity_id, "rank": rank},
        )
        return cur.fetchone()


def get_opportunity_workspace_id(
    conn: psycopg.Connection[Any],
    *,
    opportunity_id: uuid.UUID,
) -> uuid.UUID | None:
    """Find workspace_id for an opportunity ID."""
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT workspace_id
            FROM opportunities
            WHERE id = %(opportunity_id)s
              AND workspace_id IS NOT NULL
            LIMIT 1
            """,
            {"opportunity_id": opportunity_id},
        )
        row = cur.fetchone()
        return uuid.UUID(str(row[0])) if row else None


def get_opportunity_report_items(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    run_id: uuid.UUID,
    limit: int = 10,
) -> list[dict[str, Any]]:
    """Retrieve ranked opportunities with document provenance for report (F09 AC3, F10 AC5)."""
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            SELECT o.workspace_id, o.id, o.run_id, o.record_id, o.scores, o.total,
                   o.rank, o.funnel_stage, o.confidence, o.angle, o.status,
                   o.decided_by, o.decided_at, o.decision_note,
                   d.url AS original_url,
                   d.published_at,
                   d.date_status,
                   d.title AS document_title,
                   r.payload AS record_payload,
                   EXISTS (
                       SELECT 1 FROM opportunities prev_o
                       JOIN research_records prev_r
                         ON prev_o.record_id = prev_r.id
                        AND prev_o.workspace_id = prev_r.workspace_id
                       WHERE prev_o.workspace_id = o.workspace_id
                         AND (
                             prev_o.status = 'rejected'
                             OR EXISTS (
                                 SELECT 1 FROM briefs prev_b
                                 JOIN drafts prev_d
                                   ON prev_d.workspace_id = prev_b.workspace_id
                                  AND prev_d.brief_id = prev_b.id
                                 WHERE prev_b.workspace_id = prev_o.workspace_id
                                   AND prev_b.opportunity_id = prev_o.id
                                   AND prev_d.status = 'declined'
                             )
                         )
                         AND (
                             prev_o.id = o.id
                             OR prev_r.document_id = r.document_id
                             OR (r.duplicate_of IS NOT NULL AND prev_r.id = r.duplicate_of)
                             OR (prev_r.duplicate_of IS NOT NULL AND prev_r.duplicate_of = r.id)
                             OR (r.duplicate_of IS NOT NULL
                                 AND prev_r.duplicate_of = r.duplicate_of)
                         )
                   ) AS is_rejected_story
            FROM opportunities o
            JOIN research_records r ON o.record_id = r.id AND o.workspace_id = r.workspace_id
            JOIN documents d ON r.document_id = d.id AND r.workspace_id = d.workspace_id
            WHERE o.workspace_id = %(workspace_id)s
              AND o.run_id = %(run_id)s
            ORDER BY o.rank ASC NULLS LAST, o.total DESC, o.created_at ASC
            LIMIT %(limit)s
            """,
            {
                "workspace_id": workspace_id,
                "run_id": run_id,
                "limit": limit,
            },
        )
        return list(cur.fetchall())


def decide_opportunity(  # noqa: PLR0913
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    opportunity_id: uuid.UUID,
    decision: str,
    user_id: uuid.UUID,
    decided_at: datetime,
    note: str | None = None,
) -> dict[str, Any] | None:
    """Atomically transition opportunity from 'scored' to 'approved'/'rejected' (F10 AC1, AC4)."""
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            UPDATE opportunities
            SET status = %(decision)s,
                decided_by = %(user_id)s,
                decided_at = %(decided_at)s,
                decision_note = %(note)s
            WHERE workspace_id = %(workspace_id)s
              AND id = %(opportunity_id)s
              AND status = 'scored'
            RETURNING workspace_id, id, run_id, record_id, scores, total,
                      rank, funnel_stage, confidence, angle, status,
                      decided_by, decided_at, decision_note, created_at
            """,
            {
                "workspace_id": workspace_id,
                "opportunity_id": opportunity_id,
                "decision": decision,
                "user_id": user_id,
                "decided_at": decided_at,
                "note": note,
            },
        )
        return cur.fetchone()


def count_approved_opportunities(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    run_id: uuid.UUID,
) -> int:
    """Count number of approved opportunities for a run (F10 AC3)."""
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT count(*)
            FROM opportunities
            WHERE workspace_id = %(workspace_id)s
              AND run_id = %(run_id)s
              AND status = 'approved'
            """,
            {"workspace_id": workspace_id, "run_id": run_id},
        )
        row = cur.fetchone()
        return int(row[0]) if row else 0


def expire_previous_opportunities(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    campaign_id: uuid.UUID,
    current_run_id: uuid.UUID | None = None,
) -> int:
    """Expire still-scored opportunities from previous runs of the campaign (F10 AC6)."""
    with conn.cursor() as cur:
        cur.execute(
            """
            UPDATE opportunities
            SET status = 'expired'
            WHERE workspace_id = %(workspace_id)s
              AND status = 'scored'
              AND run_id IN (
                  SELECT id FROM runs
                  WHERE workspace_id = %(workspace_id)s
                    AND campaign_id = %(campaign_id)s
                    AND (%(current_run_id)s::uuid IS NULL OR id != %(current_run_id)s)
              )
            """,
            {
                "workspace_id": workspace_id,
                "campaign_id": campaign_id,
                "current_run_id": current_run_id,
            },
        )
        return int(cur.rowcount)


def insert_webhook_deliveries_for_event(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    event_id: uuid.UUID,
    event_type: str,
) -> int:
    """Schedule pending webhook delivery records for matching enabled subscriptions (F06 AC1).

    The key-share lock waits for a delete of a subscription and then skips it (#318). A save
    of a subscription does not block it.
    """
    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO webhook_deliveries (
                workspace_id, subscription_id, event_id, status, attempts, next_attempt_at
            )
            SELECT
                s.workspace_id,
                s.id,
                %(event_id)s,
                'pending',
                0,
                now()
            FROM webhook_subscriptions s
            WHERE s.workspace_id = %(workspace_id)s
              AND s.enabled = true
              AND %(event_type)s = ANY(s.event_types)
            FOR KEY SHARE OF s
            ON CONFLICT (subscription_id, event_id) DO NOTHING
            """,
            {"workspace_id": workspace_id, "event_id": event_id, "event_type": event_type},
        )
        return int(cur.rowcount)


def create_webhook_subscription(  # noqa: PLR0913
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    url: str,
    event_types: list[str],
    secret: bytes,
    created_by: uuid.UUID,
    enabled: bool = True,
) -> dict[str, Any]:
    """Persist a new webhook subscription record (F06 AC1, AC7)."""
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            INSERT INTO webhook_subscriptions (
                workspace_id, url, event_types, secret, enabled, created_by
            )
            VALUES (
                %(workspace_id)s, %(url)s, %(event_types)s, %(secret)s, %(enabled)s, %(created_by)s
            )
            RETURNING id, workspace_id, url, event_types, enabled, created_by, created_at
            """,
            {
                "workspace_id": workspace_id,
                "url": url,
                "event_types": event_types,
                "secret": secret,
                "enabled": enabled,
                "created_by": created_by,
            },
        )
        row = cur.fetchone()
        if row is None:
            msg = "Failed to insert webhook subscription"
            raise RuntimeError(msg)
        return dict(row)


def get_webhook_subscription(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    subscription_id: uuid.UUID,
    for_update: bool = False,
) -> dict[str, Any] | None:
    """Retrieve a single webhook subscription by workspace and id; `for_update` locks it."""
    lock = "FOR NO KEY UPDATE" if for_update else ""
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            f"""
            SELECT id, workspace_id, url, event_types, secret, enabled, created_by, created_at
            FROM webhook_subscriptions
            WHERE workspace_id = %(workspace_id)s AND id = %(subscription_id)s
            {lock}
            """,  # noqa: S608
            {"workspace_id": workspace_id, "subscription_id": subscription_id},
        )
        row = cur.fetchone()
        return dict(row) if row else None


def update_webhook_subscription(  # noqa: PLR0913
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    subscription_id: uuid.UUID,
    url: str | None = None,
    event_types: list[str] | None = None,
    enabled: bool | None = None,
) -> dict[str, Any] | None:
    """Modify fields on an existing webhook subscription."""
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            UPDATE webhook_subscriptions
            SET url = COALESCE(%(url)s, url),
                event_types = COALESCE(%(event_types)s, event_types),
                enabled = COALESCE(%(enabled)s, enabled)
            WHERE workspace_id = %(workspace_id)s AND id = %(subscription_id)s
            RETURNING id, workspace_id, url, event_types, enabled, created_by, created_at
            """,
            {
                "workspace_id": workspace_id,
                "subscription_id": subscription_id,
                "url": url,
                "event_types": event_types,
                "enabled": enabled,
            },
        )
        row = cur.fetchone()
        return dict(row) if row else None


def list_webhook_subscriptions(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
) -> list[dict[str, Any]]:
    """List all webhook subscriptions for a workspace (secrets omitted)."""
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            SELECT id, workspace_id, url, event_types, enabled, created_by, created_at
            FROM webhook_subscriptions
            WHERE workspace_id = %(workspace_id)s
            ORDER BY created_at DESC
            """,
            {"workspace_id": workspace_id},
        )
        return [dict(r) for r in cur.fetchall()]


def lock_webhook_subscription_for_delete(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    subscription_id: uuid.UUID,
) -> None:
    """Locks to take, in the caller's transaction, before a subscription is deleted (#318).

    One delete of a workspace at a time: the event of a delete locks the other subscriptions,
    so two deletes would wait for each other. The row lock stops new deliveries for this one.
    """
    conn.execute(
        "SELECT pg_advisory_xact_lock("
        "hashtextextended('macy.webhooks:' || %(workspace_id)s::text, 0))",
        {"workspace_id": workspace_id},
    )
    conn.execute(
        "SELECT id FROM webhook_subscriptions "
        "WHERE workspace_id = %(workspace_id)s AND id = %(subscription_id)s FOR UPDATE",
        {"workspace_id": workspace_id, "subscription_id": subscription_id},
    )


def delete_webhook_subscription(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    subscription_id: uuid.UUID,
) -> bool:
    """Remove a webhook subscription and its associated deliveries."""
    with conn.cursor() as cur:
        cur.execute(
            """
            DELETE FROM webhook_deliveries
            WHERE workspace_id = %(workspace_id)s AND subscription_id = %(subscription_id)s
            """,
            {"workspace_id": workspace_id, "subscription_id": subscription_id},
        )
        cur.execute(
            """
            DELETE FROM webhook_subscriptions
            WHERE workspace_id = %(workspace_id)s AND id = %(subscription_id)s
            """,
            {"workspace_id": workspace_id, "subscription_id": subscription_id},
        )
        return cur.rowcount > 0


def list_webhook_deliveries(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    limit: int = 50,
    subscription_id: uuid.UUID | None = None,
) -> list[dict[str, Any]]:
    """List webhook deliveries with joined subscription URL and event metadata."""
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            SELECT
                d.workspace_id,
                d.subscription_id,
                d.event_id,
                d.status,
                d.attempts,
                d.next_attempt_at,
                d.last_http_status,
                d.last_error,
                d.delivered_at,
                s.url AS subscription_url,
                e.type AS event_type,
                e.occurred_at AS event_occurred_at
            FROM webhook_deliveries d
            JOIN webhook_subscriptions s
              ON s.workspace_id = d.workspace_id AND s.id = d.subscription_id
            JOIN events e
              ON e.workspace_id = d.workspace_id AND e.id = d.event_id
            WHERE d.workspace_id = %(workspace_id)s
              AND (%(subscription_id)s::uuid IS NULL OR d.subscription_id = %(subscription_id)s)
            ORDER BY d.next_attempt_at DESC, e.occurred_at DESC
            LIMIT %(limit)s
            """,
            {"workspace_id": workspace_id, "subscription_id": subscription_id, "limit": limit},
        )
        return [dict(r) for r in cur.fetchall()]


def get_webhook_delivery(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    subscription_id: uuid.UUID,
    event_id: uuid.UUID,
) -> dict[str, Any] | None:
    """Retrieve a single webhook delivery with joined subscription URL and event metadata."""
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            SELECT
                d.workspace_id,
                d.subscription_id,
                d.event_id,
                d.status,
                d.attempts,
                d.next_attempt_at,
                d.last_http_status,
                d.last_error,
                d.delivered_at,
                s.url AS subscription_url,
                s.url,
                s.secret,
                s.enabled,
                e.type AS event_type,
                e.entity_type,
                e.entity_id,
                e.payload,
                e.occurred_at,
                e.occurred_at AS event_occurred_at
            FROM webhook_deliveries d
            JOIN webhook_subscriptions s
              ON s.workspace_id = d.workspace_id AND s.id = d.subscription_id
            JOIN events e
              ON e.workspace_id = d.workspace_id AND e.id = d.event_id
            WHERE d.workspace_id = %(workspace_id)s
              AND d.subscription_id = %(subscription_id)s
              AND d.event_id = %(event_id)s
            """,
            {
                "workspace_id": workspace_id,
                "subscription_id": subscription_id,
                "event_id": event_id,
            },
        )
        row = cur.fetchone()
        return dict(row) if row else None


def reset_webhook_delivery_for_resend(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    subscription_id: uuid.UUID,
    event_id: uuid.UUID,
) -> dict[str, Any] | None:
    """Reset a delivery to pending status for manual re-send (F06 AC4)."""
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            UPDATE webhook_deliveries
            SET status = 'pending',
                next_attempt_at = now(),
                last_error = NULL
            WHERE workspace_id = %(workspace_id)s
              AND subscription_id = %(subscription_id)s
              AND event_id = %(event_id)s
            RETURNING workspace_id, subscription_id, event_id, status, attempts, next_attempt_at
            """,
            {
                "workspace_id": workspace_id,
                "subscription_id": subscription_id,
                "event_id": event_id,
            },
        )
        row = cur.fetchone()
        return dict(row) if row else None


def fetch_due_webhook_deliveries(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID | None = None,
    batch_size: int = 10,
) -> list[dict[str, Any]]:
    """Fetch due pending/retrying deliveries with row lock (F06 AC2, AC3)."""
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            SELECT
                d.workspace_id,
                d.subscription_id,
                d.event_id,
                d.status,
                d.attempts,
                d.next_attempt_at,
                s.url,
                s.secret,
                s.enabled,
                e.type AS event_type,
                e.entity_type,
                e.entity_id,
                e.payload,
                e.occurred_at
            FROM webhook_deliveries d
            JOIN webhook_subscriptions s
              ON s.workspace_id = d.workspace_id AND s.id = d.subscription_id
            JOIN events e
              ON e.workspace_id = d.workspace_id AND e.id = d.event_id
            WHERE d.status IN ('pending', 'retrying')
              AND d.next_attempt_at <= now()
              AND (%(workspace_id)s::uuid IS NULL OR d.workspace_id = %(workspace_id)s)
            ORDER BY d.next_attempt_at ASC
            LIMIT %(batch_size)s
            FOR UPDATE OF d SKIP LOCKED
            """,
            {"batch_size": batch_size, "workspace_id": workspace_id},
        )
        return [dict(r) for r in cur.fetchall()]


def update_webhook_delivery_attempt(  # noqa: PLR0913
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    subscription_id: uuid.UUID,
    event_id: uuid.UUID,
    status: str,
    attempts: int,
    next_attempt_at: Any,
    last_http_status: int | None = None,
    last_error: str | None = None,
    delivered_at: Any = None,
) -> None:
    """Record delivery outcome following an attempt (F06 AC2, AC3)."""
    with conn.cursor() as cur:
        cur.execute(
            """
            UPDATE webhook_deliveries
            SET status = %(status)s,
                attempts = %(attempts)s,
                next_attempt_at = %(next_attempt_at)s,
                last_http_status = %(last_http_status)s,
                last_error = %(last_error)s,
                delivered_at = %(delivered_at)s
            WHERE workspace_id = %(workspace_id)s
              AND subscription_id = %(subscription_id)s
              AND event_id = %(event_id)s
            """,
            {
                "workspace_id": workspace_id,
                "subscription_id": subscription_id,
                "event_id": event_id,
                "status": status,
                "attempts": attempts,
                "next_attempt_at": next_attempt_at,
                "last_http_status": last_http_status,
                "last_error": last_error,
                "delivered_at": delivered_at,
            },
        )


def create_publication(  # noqa: PLR0913
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    url: str,
    title: str,
    published_at: datetime | None = None,
    mode: str = "live",
    status: str = "published",
    draft_id: uuid.UUID | None = None,
    destination: str = "sitemap",
    external_id: str | None = None,
    response: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Persist a publication record idempotently for a workspace (F08 AC3)."""
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            INSERT INTO publications (
                workspace_id, draft_id, destination, mode, status,
                external_id, url, title, published_at, response
            )
            VALUES (
                %(workspace_id)s, %(draft_id)s, %(destination)s, %(mode)s, %(status)s,
                %(external_id)s, %(url)s, %(title)s, %(published_at)s, %(response)s
            )
            ON CONFLICT (workspace_id, url) DO UPDATE
            SET title = EXCLUDED.title,
                published_at = COALESCE(EXCLUDED.published_at, publications.published_at),
                response = COALESCE(EXCLUDED.response, publications.response)
            WHERE publications.destination = EXCLUDED.destination
            RETURNING id, workspace_id, draft_id, destination, mode, status,
                      external_id, url, title, published_at, error, response, created_at,
                      (xmax = 0) AS is_new
            """,
            {
                "workspace_id": workspace_id,
                "draft_id": draft_id,
                "destination": destination,
                "mode": mode,
                "status": status,
                "external_id": external_id,
                "url": url,
                "title": title,
                "published_at": published_at,
                "response": Jsonb(response) if response is not None else None,
            },
        )
        row = cur.fetchone()
        # None: a row from another destination (a real publisher) owns this URL; keep it.
        return {"is_new": False, "skipped": True} if row is None else dict(row)


def upsert_draft_publication(  # noqa: PLR0913
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    draft_id: uuid.UUID,
    destination: str,
    mode: str,
    status: str,
    title: str,
    external_id: str | None = None,
    url: str | None = None,
    published_at: datetime | None = None,
    scheduled_at: datetime | None = None,
    error: str | None = None,
    response: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Upsert a draft publication idempotently by (workspace_id, draft_id, destination) (F16).

    A row imported from a sitemap for the same URL gives way to the real publication.
    """
    with conn.cursor(row_factory=dict_row) as cur:
        if url is not None:
            cur.execute(
                """
                DELETE FROM publications
                WHERE workspace_id = %(workspace_id)s AND url = %(url)s
                  AND destination = 'sitemap' AND draft_id IS NULL
                """,
                {"workspace_id": workspace_id, "url": url},
            )
        cur.execute(
            """
            INSERT INTO publications (
                workspace_id, draft_id, destination, mode, status,
                external_id, url, title, published_at, scheduled_at, error, response
            )
            VALUES (
                %(workspace_id)s, %(draft_id)s, %(destination)s, %(mode)s, %(status)s,
                %(external_id)s, %(url)s, %(title)s, %(published_at)s, %(scheduled_at)s,
                %(error)s, %(response)s
            )
            ON CONFLICT (workspace_id, draft_id, destination) DO UPDATE
            -- A failed retry keeps what already succeeded and records only its error.
            SET (mode, status, title, url, scheduled_at, response) = (
                  SELECT CASE WHEN keep THEN publications.mode ELSE EXCLUDED.mode END,
                         CASE WHEN keep THEN publications.status ELSE EXCLUDED.status END,
                         CASE WHEN keep THEN publications.title ELSE EXCLUDED.title END,
                         CASE WHEN keep THEN publications.url ELSE EXCLUDED.url END,
                         CASE WHEN keep THEN publications.scheduled_at
                              ELSE EXCLUDED.scheduled_at END,
                         CASE WHEN keep THEN publications.response
                              ELSE COALESCE(EXCLUDED.response, publications.response) END
                  FROM (SELECT publications.status = 'published'
                               AND EXCLUDED.status = 'failed' AS keep) k
                ),
                external_id = COALESCE(EXCLUDED.external_id, publications.external_id),
                published_at = COALESCE(EXCLUDED.published_at, publications.published_at),
                error = EXCLUDED.error
            WHERE publications.workspace_id = %(workspace_id)s
            RETURNING id, workspace_id, draft_id, destination, mode, status,
                      external_id, url, title, published_at, error, response, created_at,
                      (xmax = 0) AS is_new
            """,
            {
                "workspace_id": workspace_id,
                "draft_id": draft_id,
                "destination": destination,
                "mode": mode,
                "status": status,
                "external_id": external_id,
                "url": url,
                "title": title,
                "published_at": published_at,
                "scheduled_at": scheduled_at,
                "error": error,
                "response": Jsonb(response) if response is not None else None,
            },
        )
        row = cur.fetchone()
        if row is None:  # pragma: no cover
            msg = f"Failed to upsert publication for draft {draft_id}"
            raise RuntimeError(msg)
        return dict(row)


def get_publication(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    publication_id: uuid.UUID,
) -> dict[str, Any] | None:
    """Retrieve publication record by ID for a workspace (F08 AC3)."""
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            SELECT id, workspace_id, draft_id, destination, mode, status,
                   external_id, url, title, published_at, error, response, created_at
            FROM publications
            WHERE workspace_id = %(workspace_id)s
              AND id = %(publication_id)s
            """,
            {"workspace_id": workspace_id, "publication_id": publication_id},
        )
        row = cur.fetchone()
        return dict(row) if row is not None else None


def get_publication_by_url(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    url: str,
) -> dict[str, Any] | None:
    """Retrieve publication row by URL for a specific workspace (F08 AC3)."""
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            SELECT id, workspace_id, draft_id, destination, mode, status,
                   external_id, url, title, published_at, error, response, created_at
            FROM publications
            WHERE workspace_id = %(workspace_id)s
              AND url = %(url)s
            """,
            {"workspace_id": workspace_id, "url": url},
        )
        row = cur.fetchone()
        return dict(row) if row is not None else None


def get_publication_for_draft(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    draft_id: uuid.UUID,
    destination: str | None = None,
) -> dict[str, Any] | None:
    """Retrieve latest publication record for a draft in a workspace (F16)."""
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            SELECT id, workspace_id, draft_id, destination, mode, status,
                   external_id, url, title, published_at, error, response, created_at
            FROM publications
            WHERE workspace_id = %(workspace_id)s
              AND draft_id = %(draft_id)s
              AND (%(destination)s::text IS NULL OR destination = %(destination)s)
            ORDER BY created_at DESC
            LIMIT 1
            """,
            {
                "workspace_id": workspace_id,
                "draft_id": draft_id,
                "destination": destination,
            },
        )
        row = cur.fetchone()
        return dict(row) if row is not None else None


def list_publications_for_draft(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    draft_id: uuid.UUID,
) -> list[dict[str, Any]]:
    """List all publication records for a draft within a workspace (F16)."""
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            SELECT id, workspace_id, draft_id, destination, mode, status,
                   external_id, url, title, published_at, error, response, created_at
            FROM publications
            WHERE workspace_id = %(workspace_id)s
              AND draft_id = %(draft_id)s
            ORDER BY created_at DESC
            """,
            {"workspace_id": workspace_id, "draft_id": draft_id},
        )
        return [dict(r) for r in cur.fetchall()]


def list_publications(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    limit: int = 100,
) -> list[dict[str, Any]]:
    """Retrieve list of publication rows for a workspace (F08 AC3)."""
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            SELECT id, workspace_id, draft_id, destination, mode, status,
                   external_id, url, title, published_at, error, response, created_at,
                   count(*) OVER () AS total,
                   count(*) FILTER (WHERE status = 'published' AND mode IS DISTINCT FROM 'draft')
                     OVER () AS live
            FROM publications
            WHERE workspace_id = %(workspace_id)s
            ORDER BY published_at DESC NULLS LAST, created_at DESC
            LIMIT %(limit)s
            """,
            {"workspace_id": workspace_id, "limit": limit},
        )
        return [dict(r) for r in cur.fetchall()]


def find_similar_publication(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    title: str,
    threshold: float = 0.60,
) -> dict[str, Any] | None:
    """Locate most similar publication meeting trigram similarity threshold (F08 AC4)."""
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            SELECT id, workspace_id, title, url, published_at,
                   similarity(title, %(title)s) AS similarity
            FROM publications
            WHERE workspace_id = %(workspace_id)s
              AND similarity(title, %(title)s) >= %(threshold)s
            ORDER BY similarity DESC
            LIMIT 1
            """,
            {
                "workspace_id": workspace_id,
                "title": title,
                "threshold": threshold,
            },
        )
        row = cur.fetchone()
        return dict(row) if row is not None else None


def get_fresh_keywords_from_cache(  # noqa: PLR0913
    conn: psycopg.Connection[Any],
    *,
    provider: str,
    locale: str,
    market: str,
    normalized_keywords: list[str],
    max_age_days: int = 30,
) -> dict[str, dict[str, Any]]:
    """Retrieve fresh keyword data from global keyword_cache (F11 AC2)."""
    if not normalized_keywords:
        return {}
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            SELECT keyword_norm, data, fetched_at
            FROM keyword_cache
            WHERE provider = %(provider)s
              AND locale = %(locale)s
              AND market = %(market)s
              AND keyword_norm = ANY(%(keywords)s)
              AND fetched_at >= NOW() - (%(max_age_days)s || ' days')::interval
            """,
            {
                "provider": provider,
                "locale": locale,
                "market": market.lower(),
                "keywords": normalized_keywords,
                "max_age_days": max_age_days,
            },
        )
        rows = cur.fetchall()
        result: dict[str, dict[str, Any]] = {}
        for r in rows:
            data = r["data"]
            if isinstance(data, dict):
                result[r["keyword_norm"]] = data
        return result


def upsert_keyword_cache(
    conn: psycopg.Connection[Any],
    *,
    provider: str,
    locale: str,
    market: str,
    keywords_data: list[dict[str, Any]],
) -> None:
    """Insert or update keyword data in global keyword_cache (F11 AC1, AC2)."""
    if not keywords_data:
        return
    with conn.cursor() as cur:
        for kw in keywords_data:
            keyword_norm = kw.get("keyword_norm") or kw.get("keyword", "")
            if not keyword_norm:
                continue
            cur.execute(
                """
                INSERT INTO keyword_cache (
                    provider, locale, market, keyword_norm, data, fetched_at
                )
                VALUES (%(provider)s, %(locale)s, %(market)s, %(keyword_norm)s, %(data)s, NOW())
                ON CONFLICT (provider, locale, market, keyword_norm)
                DO UPDATE SET
                    data = EXCLUDED.data,
                    fetched_at = EXCLUDED.fetched_at
                """,
                {
                    "provider": provider,
                    "locale": locale,
                    "market": market.lower(),
                    "keyword_norm": keyword_norm,
                    "data": Jsonb(kw.get("data") or kw),
                },
            )
    conn.commit()


def get_opportunity_context(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    opportunity_id: uuid.UUID,
) -> dict[str, Any] | None:
    """Retrieve approved/scored opportunity joined with source record, doc, run, and campaign."""
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            SELECT o.workspace_id, o.id, o.run_id, o.record_id, o.scores, o.total,
                   o.rank, o.funnel_stage, o.confidence, o.angle, o.status,
                   o.decided_by, o.decided_at, o.decision_note,
                   r.document_id AS primary_document_id,
                   r.payload AS record_payload,
                   d.url AS document_url,
                   d.canonical_url AS document_canonical_url,
                   d.title AS document_title,
                   d.extracted_text AS document_extracted_text,
                   d.published_at AS document_published_at,
                   d.date_status AS document_date_status,
                   d.fetch_status AS document_fetch_status,
                   d.meta AS document_meta,
                   s.name AS source_name,
                   s.role AS source_role,
                   run.campaign_id,
                   c.name AS campaign_name,
                   c.locale AS campaign_locale,
                   c.market AS campaign_market,
                   c.config AS campaign_config,
                   w.industry_pack AS industry_pack,
                   COALESCE(w.config, '{}'::jsonb) AS workspace_config
            FROM opportunities o
            JOIN research_records r
              ON r.workspace_id = o.workspace_id AND r.id = o.record_id
            JOIN documents d
              ON d.workspace_id = r.workspace_id AND d.id = r.document_id
            LEFT JOIN sources s
              ON s.id = d.source_id
             AND (s.workspace_id = d.workspace_id OR s.workspace_id IS NULL)
            JOIN runs run
              ON run.workspace_id = o.workspace_id AND run.id = o.run_id
            JOIN campaigns c
              ON c.workspace_id = run.workspace_id AND c.id = run.campaign_id
            JOIN workspaces w
              ON w.id = o.workspace_id
            WHERE o.workspace_id = %(workspace_id)s
              AND o.id = %(opportunity_id)s
            """,
            {"workspace_id": workspace_id, "opportunity_id": opportunity_id},
        )
        row = cur.fetchone()
        return dict(row) if row is not None else None


def list_evidence_documents(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    roles: tuple[str, ...] = ("data", "management"),
    limit: int = 20,
) -> list[dict[str, Any]]:
    """List extracted documents in workspace sourced from evidence roles (data/management)."""
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            SELECT d.workspace_id, d.id, d.source_id, d.url, d.canonical_url,
                   d.title, d.lang, d.published_at, d.date_status, d.fetch_status,
                   d.extracted_text, d.meta, s.name AS source_name, s.role AS source_role
            FROM documents d
            JOIN sources s
              ON s.id = d.source_id
             AND (s.workspace_id = d.workspace_id OR s.workspace_id IS NULL)
            WHERE d.workspace_id = %(workspace_id)s
              AND d.fetch_status = 'ok'
              AND s.role = ANY(%(roles)s)
            ORDER BY d.published_at DESC NULLS LAST, d.fetched_at DESC
            LIMIT %(limit)s
            """,
            {
                "workspace_id": workspace_id,
                "roles": list(roles),
                "limit": limit,
            },
        )
        return [dict(r) for r in cur.fetchall()]


def create_next_brief_version(  # noqa: PLR0913
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    opportunity_id: uuid.UUID,
    brand_profile_id: uuid.UUID,
    prompt_version: str,
    keywords: list[dict[str, Any]],
    schema_version: int,
    payload: dict[str, Any],
) -> dict[str, Any]:
    """Atomically insert version = MAX(version) + 1 into briefs scoped by workspace."""
    with conn.transaction(), conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            SELECT id
            FROM opportunities
            WHERE workspace_id = %(workspace_id)s
              AND id = %(opportunity_id)s
            FOR UPDATE
            """,
            {"workspace_id": workspace_id, "opportunity_id": opportunity_id},
        )
        if cur.fetchone() is None:
            msg = f"Opportunity {opportunity_id} not found in workspace {workspace_id}"
            raise ValueError(msg)

        cur.execute(
            """
            INSERT INTO briefs (
                workspace_id, opportunity_id, version, brand_profile_id,
                prompt_version, keywords, schema_version, payload
            )
            VALUES (
                %(workspace_id)s,
                %(opportunity_id)s,
                (
                    SELECT COALESCE(MAX(version), 0) + 1
                    FROM briefs
                    WHERE workspace_id = %(workspace_id)s
                      AND opportunity_id = %(opportunity_id)s
                ),
                %(brand_profile_id)s,
                %(prompt_version)s,
                %(keywords)s,
                %(schema_version)s,
                %(payload)s
            )
            RETURNING workspace_id, id, opportunity_id, version, brand_profile_id,
                      prompt_version, keywords, schema_version, payload, created_at
            """,
            {
                "workspace_id": workspace_id,
                "opportunity_id": opportunity_id,
                "brand_profile_id": brand_profile_id,
                "prompt_version": prompt_version,
                "keywords": Jsonb(keywords),
                "schema_version": schema_version,
                "payload": Jsonb(payload),
            },
        )
        row = cur.fetchone()
        if row is None:  # pragma: no cover
            msg = f"Failed to create brief for opportunity {opportunity_id}"
            raise RuntimeError(msg)
        return dict(row)


def get_brief(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    brief_id: uuid.UUID,
) -> dict[str, Any] | None:
    """Retrieve a brief row by ID within a workspace."""
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            SELECT workspace_id, id, opportunity_id, version, brand_profile_id,
                   prompt_version, keywords, schema_version, payload, created_at
            FROM briefs
            WHERE workspace_id = %(workspace_id)s
              AND id = %(brief_id)s
            """,
            {"workspace_id": workspace_id, "brief_id": brief_id},
        )
        row = cur.fetchone()
        return dict(row) if row is not None else None


def get_latest_brief_for_opportunity(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    opportunity_id: uuid.UUID,
) -> dict[str, Any] | None:
    """Retrieve the latest brief version for an opportunity within a workspace."""
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            SELECT workspace_id, id, opportunity_id, version, brand_profile_id,
                   prompt_version, keywords, schema_version, payload, created_at
            FROM briefs
            WHERE workspace_id = %(workspace_id)s
              AND opportunity_id = %(opportunity_id)s
            ORDER BY version DESC
            LIMIT 1
            """,
            {"workspace_id": workspace_id, "opportunity_id": opportunity_id},
        )
        row = cur.fetchone()
        return dict(row) if row is not None else None


def list_briefs(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    opportunity_id: uuid.UUID | None = None,
) -> list[dict[str, Any]]:
    """List brief versions in a workspace, optionally filtered by opportunity_id."""
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            SELECT workspace_id, id, opportunity_id, version, brand_profile_id,
                   prompt_version, keywords, schema_version, payload, created_at
            FROM briefs
            WHERE workspace_id = %(workspace_id)s
              AND (%(opportunity_id)s::uuid IS NULL OR opportunity_id = %(opportunity_id)s)
            ORDER BY version DESC, created_at DESC
            """,
            {"workspace_id": workspace_id, "opportunity_id": opportunity_id},
        )
        return [dict(r) for r in cur.fetchall()]


def list_latest_briefs_for_run(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    run_id: uuid.UUID,
) -> dict[uuid.UUID, dict[str, Any]]:
    """Retrieve the latest brief version keyed by opportunity_id for all opps in a run."""
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            SELECT DISTINCT ON (b.opportunity_id)
                   b.workspace_id, b.id, b.opportunity_id, b.version,
                   b.brand_profile_id, b.prompt_version, b.keywords,
                   b.schema_version, b.payload, b.created_at
            FROM briefs b
            JOIN opportunities o
              ON o.workspace_id = b.workspace_id
             AND o.id = b.opportunity_id
            WHERE b.workspace_id = %(workspace_id)s
              AND o.workspace_id = %(workspace_id)s
              AND o.run_id = %(run_id)s
            ORDER BY b.opportunity_id, b.version DESC
            """,
            {"workspace_id": workspace_id, "run_id": run_id},
        )
        return {uuid.UUID(str(r["opportunity_id"])): dict(r) for r in cur.fetchall()}


def get_brief_writing_context(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    brief_id: uuid.UUID,
) -> dict[str, Any] | None:
    """Retrieve brief joined with opportunity, primary document, brand, run, and campaign."""
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            SELECT b.workspace_id, b.id, b.opportunity_id, b.version AS brief_version,
                   b.brand_profile_id, b.prompt_version AS brief_prompt_version,
                   b.keywords, b.schema_version AS brief_schema_version,
                   b.payload AS brief_payload, b.created_at AS brief_created_at,
                   bp.version AS brand_version, bp.payload AS brand_payload,
                   o.run_id, o.record_id, o.funnel_stage, o.angle, o.status AS opportunity_status,
                   r.document_id AS primary_document_id, r.payload AS record_payload,
                   d.url AS document_url, d.canonical_url AS document_canonical_url,
                   d.title AS document_title, d.extracted_text AS document_extracted_text,
                   d.published_at AS document_published_at, d.date_status AS document_date_status,
                   d.meta AS document_meta,
                   run.campaign_id,
                   c.name AS campaign_name, c.locale AS campaign_locale,
                   c.market AS campaign_market, c.config AS campaign_config,
                   w.industry_pack AS industry_pack,
                   COALESCE(w.config, '{}'::jsonb) AS workspace_config
            FROM briefs b
            JOIN brand_profiles bp
              ON bp.workspace_id = b.workspace_id AND bp.id = b.brand_profile_id
            JOIN opportunities o
              ON o.workspace_id = b.workspace_id AND o.id = b.opportunity_id
            JOIN research_records r
              ON r.workspace_id = o.workspace_id AND r.id = o.record_id
            JOIN documents d
              ON d.workspace_id = r.workspace_id AND d.id = r.document_id
            JOIN runs run
              ON run.workspace_id = o.workspace_id AND run.id = o.run_id
            JOIN campaigns c
              ON c.workspace_id = run.workspace_id AND c.id = run.campaign_id
            JOIN workspaces w
              ON w.id = b.workspace_id
            WHERE b.workspace_id = %(workspace_id)s
              AND b.id = %(brief_id)s
            """,
            {"workspace_id": workspace_id, "brief_id": brief_id},
        )
        row = cur.fetchone()
        return dict(row) if row is not None else None


def create_next_draft_revision(  # noqa: PLR0913
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    brief_id: uuid.UUID,
    prompt_version: str,
    schema_version: int,
    payload: dict[str, Any],
    claims: list[dict[str, Any]],
    status: str = "draft",
    revision: int | None = None,
) -> dict[str, Any]:
    """Atomically insert draft revision into drafts and draft_claims."""
    with conn.transaction(), conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            SELECT id
            FROM briefs
            WHERE workspace_id = %(workspace_id)s
              AND id = %(brief_id)s
            FOR UPDATE
            """,
            {"workspace_id": workspace_id, "brief_id": brief_id},
        )
        if cur.fetchone() is None:
            msg = f"Brief {brief_id} not found in workspace {workspace_id}"
            raise ValueError(msg)

        cur.execute(
            """
            INSERT INTO drafts (
                workspace_id, brief_id, revision, status,
                prompt_version, schema_version, payload
            )
            VALUES (
                %(workspace_id)s,
                %(brief_id)s,
                COALESCE(
                    %(explicit_revision)s::bigint,
                    (
                        SELECT COALESCE(MAX(revision), -1) + 1
                        FROM drafts
                        WHERE workspace_id = %(workspace_id)s
                          AND brief_id = %(brief_id)s
                    )
                ),
                %(status)s,
                %(prompt_version)s,
                %(schema_version)s,
                %(payload)s
            )
            RETURNING workspace_id, id, brief_id, revision, status,
                      prompt_version, schema_version, payload,
                      decision_note, decided_by, decided_at, created_at
            """,
            {
                "workspace_id": workspace_id,
                "brief_id": brief_id,
                "explicit_revision": revision,
                "status": status,
                "prompt_version": prompt_version,
                "schema_version": schema_version,
                "payload": Jsonb(payload),
            },
        )
        draft_row = cur.fetchone()
        if draft_row is None:  # pragma: no cover
            msg = f"Failed to create draft for brief {brief_id}"
            raise RuntimeError(msg)

        draft_id = uuid.UUID(str(draft_row["id"]))
        for idx, claim in enumerate(claims):
            raw_doc_id = claim.get("document_id") or claim.get("source_id")
            doc_uuid = uuid.UUID(str(raw_doc_id)) if raw_doc_id is not None else None
            cur.execute(
                """
                INSERT INTO draft_claims (
                    workspace_id, draft_id, idx, kind, text, document_id
                )
                VALUES (
                    %(workspace_id)s, %(draft_id)s, %(idx)s,
                    %(kind)s, %(text)s, %(document_id)s
                )
                """,
                {
                    "workspace_id": workspace_id,
                    "draft_id": draft_id,
                    "idx": idx,
                    "kind": str(claim.get("kind") or "analysis"),
                    "text": str(claim.get("text") or ""),
                    "document_id": doc_uuid,
                },
            )
        return dict(draft_row)


def get_draft(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    draft_id: uuid.UUID,
) -> dict[str, Any] | None:
    """Retrieve a draft row by ID within a workspace."""
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            SELECT workspace_id, id, brief_id, revision, status,
                   prompt_version, schema_version, payload,
                   decision_note, decided_by, decided_at, created_at
            FROM drafts
            WHERE workspace_id = %(workspace_id)s
              AND id = %(draft_id)s
            """,
            {"workspace_id": workspace_id, "draft_id": draft_id},
        )
        row = cur.fetchone()
        return dict(row) if row is not None else None


def get_draft_workspace_id(
    conn: psycopg.Connection[Any],
    *,
    draft_id: uuid.UUID,
) -> uuid.UUID | None:
    """Find workspace_id for a draft ID."""
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT workspace_id
            FROM drafts
            WHERE id = %(draft_id)s
              AND workspace_id IS NOT NULL
            LIMIT 1
            """,
            {"draft_id": draft_id},
        )
        row = cur.fetchone()
        return uuid.UUID(str(row[0])) if row else None


def get_latest_draft_for_brief(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    brief_id: uuid.UUID,
) -> dict[str, Any] | None:
    """Retrieve the latest draft revision for a brief within a workspace."""
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            SELECT workspace_id, id, brief_id, revision, status,
                   prompt_version, schema_version, payload,
                   decision_note, decided_by, decided_at, created_at
            FROM drafts
            WHERE workspace_id = %(workspace_id)s
              AND brief_id = %(brief_id)s
            ORDER BY revision DESC
            LIMIT 1
            """,
            {"workspace_id": workspace_id, "brief_id": brief_id},
        )
        row = cur.fetchone()
        return dict(row) if row is not None else None


def list_drafts(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    brief_id: uuid.UUID | None = None,
) -> list[dict[str, Any]]:
    """List draft revisions in a workspace, optionally filtered by brief_id."""
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            SELECT workspace_id, id, brief_id, revision, status,
                   prompt_version, schema_version, payload,
                   decision_note, decided_by, decided_at, created_at
            FROM drafts
            WHERE workspace_id = %(workspace_id)s
              AND (%(brief_id)s::uuid IS NULL OR brief_id = %(brief_id)s)
            ORDER BY revision DESC, created_at DESC
            """,
            {"workspace_id": workspace_id, "brief_id": brief_id},
        )
        return [dict(r) for r in cur.fetchall()]


def list_draft_claims(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    draft_id: uuid.UUID,
) -> list[dict[str, Any]]:
    """List persisted draft_claims rows ordered by idx, joined with source document metadata."""
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            SELECT dc.workspace_id, dc.draft_id, dc.idx, dc.kind, dc.text, dc.document_id,
                   d.title AS document_title, d.url AS document_url,
                   d.canonical_url AS document_canonical_url,
                   d.published_at AS document_published_at,
                   d.date_status AS document_date_status
            FROM draft_claims dc
            LEFT JOIN documents d
              ON d.workspace_id = dc.workspace_id
             AND d.id = dc.document_id
            WHERE dc.workspace_id = %(workspace_id)s
              AND dc.draft_id = %(draft_id)s
            ORDER BY dc.idx ASC
            """,
            {"workspace_id": workspace_id, "draft_id": draft_id},
        )
        return [dict(r) for r in cur.fetchall()]


def get_max_draft_revision_for_opportunity(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    opportunity_id: uuid.UUID,
) -> int | None:
    """Return the highest draft revision across all brief versions for an opportunity."""
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT MAX(d.revision)
            FROM drafts d
            JOIN briefs b
              ON b.workspace_id = d.workspace_id
             AND b.id = d.brief_id
            WHERE d.workspace_id = %(workspace_id)s
              AND b.workspace_id = %(workspace_id)s
              AND b.opportunity_id = %(opportunity_id)s
            """,
            {"workspace_id": workspace_id, "opportunity_id": opportunity_id},
        )
        row = cur.fetchone()
        return int(row[0]) if row and row[0] is not None else None


def get_draft_evaluation_context(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    draft_id: uuid.UUID,
) -> dict[str, Any] | None:
    """Load draft joined with brief, brand, opportunity, primary doc, run, and campaign."""
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            SELECT d.workspace_id, d.id, d.brief_id, d.revision, d.status,
                   d.prompt_version AS draft_prompt_version,
                   d.schema_version AS draft_schema_version,
                   d.payload AS draft_payload,
                   b.opportunity_id, b.version AS brief_version,
                   b.brand_profile_id, b.payload AS brief_payload,
                   bp.version AS brand_version, bp.payload AS brand_payload,
                   o.run_id, o.funnel_stage, o.status AS opportunity_status,
                   (o.scores ? 'external') AS idea_from_import,
                   r.document_id AS primary_document_id,
                   run.campaign_id,
                   c.locale AS campaign_locale, c.market AS campaign_market,
                   c.config AS campaign_config,
                   w.industry_pack AS industry_pack,
                   COALESCE(w.config, '{}'::jsonb) AS workspace_config
            FROM drafts d
            JOIN briefs b
              ON b.workspace_id = d.workspace_id AND b.id = d.brief_id
            JOIN brand_profiles bp
              ON bp.workspace_id = b.workspace_id AND bp.id = b.brand_profile_id
            JOIN opportunities o
              ON o.workspace_id = b.workspace_id AND o.id = b.opportunity_id
            JOIN research_records r
              ON r.workspace_id = o.workspace_id AND r.id = o.record_id
            JOIN runs run
              ON run.workspace_id = o.workspace_id AND run.id = o.run_id
            JOIN campaigns c
              ON c.workspace_id = run.workspace_id AND c.id = run.campaign_id
            JOIN workspaces w
              ON w.id = d.workspace_id
            WHERE d.workspace_id = %(workspace_id)s
              AND d.id = %(draft_id)s
            """,
            {"workspace_id": workspace_id, "draft_id": draft_id},
        )
        row = cur.fetchone()
        return dict(row) if row is not None else None


def transition_draft_status(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    draft_id: uuid.UUID,
    expected_statuses: tuple[str, ...],
    new_status: str,
) -> dict[str, Any] | None:
    """Guarded atomic draft status transition; forbids revision 2 from moving to 'revision'."""
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            UPDATE drafts
            SET status = %(new_status)s
            WHERE workspace_id = %(workspace_id)s
              AND id = %(draft_id)s
              AND status = ANY(%(expected_statuses)s)
              AND (%(new_status)s <> 'revision' OR revision < 2)
            RETURNING workspace_id, id, brief_id, revision, status,
                      prompt_version, schema_version, payload,
                      decision_note, decided_by, decided_at, created_at
            """,
            {
                "workspace_id": workspace_id,
                "draft_id": draft_id,
                "expected_statuses": list(expected_statuses),
                "new_status": new_status,
            },
        )
        row = cur.fetchone()
    conn.commit()
    return dict(row) if row is not None else None


def upsert_quality_report(  # noqa: PLR0913
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    draft_id: uuid.UUID,
    verdict: str,
    score: float | Decimal | None,
    checks: dict[str, Any],
    findings: list[dict[str, Any]],
    evaluator_model: str,
    prompt_version: str,
) -> dict[str, Any]:
    """Persist 1:1 quality report for a draft revision scoped by workspace."""
    norm_score = Decimal(str(round(float(score), 2))) if score is not None else None
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            INSERT INTO quality_reports (
                workspace_id, draft_id, verdict, score, checks,
                findings, evaluator_model, prompt_version
            )
            VALUES (
                %(workspace_id)s, %(draft_id)s, %(verdict)s, %(score)s, %(checks)s,
                %(findings)s, %(evaluator_model)s, %(prompt_version)s
            )
            ON CONFLICT (draft_id) DO UPDATE
            SET verdict = EXCLUDED.verdict,
                score = EXCLUDED.score,
                checks = EXCLUDED.checks,
                findings = EXCLUDED.findings,
                evaluator_model = EXCLUDED.evaluator_model,
                prompt_version = EXCLUDED.prompt_version
            WHERE quality_reports.workspace_id = %(workspace_id)s
            RETURNING workspace_id, draft_id, verdict, score, checks,
                      findings, evaluator_model, prompt_version, created_at
            """,
            {
                "workspace_id": workspace_id,
                "draft_id": draft_id,
                "verdict": verdict,
                "score": norm_score,
                "checks": Jsonb(checks),
                "findings": Jsonb(findings),
                "evaluator_model": evaluator_model,
                "prompt_version": prompt_version,
            },
        )
        row = cur.fetchone()
    conn.commit()
    if row is None:  # pragma: no cover
        msg = f"Failed to upsert quality_report for draft {draft_id}"
        raise RuntimeError(msg)
    return dict(row)


def get_quality_report(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    draft_id: uuid.UUID,
) -> dict[str, Any] | None:
    """Retrieve quality report for a draft within a workspace."""
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            SELECT workspace_id, draft_id, verdict, score, checks,
                   findings, evaluator_model, prompt_version, created_at
            FROM quality_reports
            WHERE workspace_id = %(workspace_id)s
              AND draft_id = %(draft_id)s
            """,
            {"workspace_id": workspace_id, "draft_id": draft_id},
        )
        row = cur.fetchone()
        return dict(row) if row is not None else None


def list_recent_drafts(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    exclude_opportunity_id: uuid.UUID | None = None,
    limit: int = 10,
) -> list[dict[str, Any]]:
    """Latest draft of each other opportunity in a workspace, newest first (M18-02)."""
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            SELECT id, opportunity_id, payload, created_at FROM (
                SELECT DISTINCT ON (b.opportunity_id)
                       d.id, b.opportunity_id, d.payload, d.created_at
                FROM drafts d
                JOIN briefs b ON b.workspace_id = d.workspace_id AND b.id = d.brief_id
                WHERE d.workspace_id = %(workspace_id)s
                  AND (%(exclude)s::uuid IS NULL OR b.opportunity_id <> %(exclude)s)
                ORDER BY b.opportunity_id, d.created_at DESC
            ) latest
            ORDER BY created_at DESC
            LIMIT %(limit)s
            """,
            {"workspace_id": workspace_id, "exclude": exclude_opportunity_id, "limit": limit},
        )
        return [dict(r) for r in cur.fetchall()]


def find_recent_serp_digest(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    keyword: str,
    since: datetime,
) -> dict[str, Any] | None:
    """Newest cached SERP digest for a keyword in a workspace, if created after `since`."""
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            SELECT serp_digest FROM review_reports
            WHERE workspace_id = %(workspace_id)s
              AND serp_digest->>'keyword' = %(keyword)s
              AND created_at > %(since)s
            ORDER BY created_at DESC
            LIMIT 1
            """,
            {"workspace_id": workspace_id, "keyword": keyword, "since": since},
        )
        row = cur.fetchone()
        return dict(row["serp_digest"]) if row is not None else None


def upsert_review_report(  # noqa: PLR0913
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    draft_id: uuid.UUID,
    verdict: str,
    findings: list[dict[str, Any]],
    human_input_notes: list[str],
    sameness: dict[str, Any],
    serp_digest: dict[str, Any] | None,
    reviewer_model: str,
    prompt_version: str,
) -> dict[str, Any]:
    """Persist the 1:1 editorial review report for a draft revision (M18-02)."""
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            INSERT INTO review_reports (
                workspace_id, draft_id, verdict, findings, human_input_notes,
                sameness, serp_digest, reviewer_model, prompt_version
            )
            VALUES (
                %(workspace_id)s, %(draft_id)s, %(verdict)s, %(findings)s, %(notes)s,
                %(sameness)s, %(serp)s, %(model)s, %(prompt_version)s
            )
            ON CONFLICT (draft_id) DO UPDATE
            SET verdict = EXCLUDED.verdict,
                findings = EXCLUDED.findings,
                human_input_notes = EXCLUDED.human_input_notes,
                sameness = EXCLUDED.sameness,
                serp_digest = EXCLUDED.serp_digest,
                reviewer_model = EXCLUDED.reviewer_model,
                prompt_version = EXCLUDED.prompt_version
            WHERE review_reports.workspace_id = %(workspace_id)s
            RETURNING workspace_id, draft_id, verdict, findings, human_input_notes,
                      sameness, serp_digest, reviewer_model, prompt_version, created_at
            """,
            {
                "workspace_id": workspace_id,
                "draft_id": draft_id,
                "verdict": verdict,
                "findings": Jsonb(findings),
                "notes": Jsonb(human_input_notes),
                "sameness": Jsonb(sameness),
                "serp": Jsonb(serp_digest) if serp_digest is not None else None,
                "model": reviewer_model,
                "prompt_version": prompt_version,
            },
        )
        row = cur.fetchone()
    conn.commit()
    if row is None:  # pragma: no cover
        msg = f"Failed to upsert review_report for draft {draft_id}"
        raise RuntimeError(msg)
    return dict(row)


def get_review_report(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    draft_id: uuid.UUID,
) -> dict[str, Any] | None:
    """Retrieve the editorial review report for a draft within a workspace (M18-02)."""
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            SELECT workspace_id, draft_id, verdict, findings, human_input_notes,
                   sameness, serp_digest, reviewer_model, prompt_version, created_at
            FROM review_reports
            WHERE workspace_id = %(workspace_id)s AND draft_id = %(draft_id)s
            """,
            {"workspace_id": workspace_id, "draft_id": draft_id},
        )
        row = cur.fetchone()
        return dict(row) if row is not None else None


def list_quality_reports(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    brief_id: uuid.UUID | None = None,
) -> list[dict[str, Any]]:
    """List quality reports in a workspace, optionally filtered by brief_id."""
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            SELECT qr.workspace_id, qr.draft_id, qr.verdict, qr.score, qr.checks,
                   qr.findings, qr.evaluator_model, qr.prompt_version, qr.created_at
            FROM quality_reports qr
            JOIN drafts d
              ON d.workspace_id = qr.workspace_id
             AND d.id = qr.draft_id
            WHERE qr.workspace_id = %(workspace_id)s
              AND (%(brief_id)s::uuid IS NULL OR d.brief_id = %(brief_id)s)
            ORDER BY d.revision DESC, qr.created_at DESC
            """,
            {"workspace_id": workspace_id, "brief_id": brief_id},
        )
        return [dict(r) for r in cur.fetchall()]


def return_opportunity_to_pool(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    opportunity_id: uuid.UUID,
    note: str | None = None,
) -> dict[str, Any] | None:
    """Return an approved opportunity back to 'scored' pool after research REJECT."""
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            UPDATE opportunities
            SET status = 'scored',
                decided_by = NULL,
                decided_at = NULL,
                decision_note = COALESCE(%(note)s, decision_note)
            WHERE workspace_id = %(workspace_id)s
              AND id = %(opportunity_id)s
              AND status = 'approved'
            RETURNING workspace_id, id, run_id, record_id, scores, total, rank,
                      funnel_stage, confidence, angle, status, decided_by, decided_at,
                      decision_note, created_at
            """,
            {
                "workspace_id": workspace_id,
                "opportunity_id": opportunity_id,
                "note": note,
            },
        )
        row = cur.fetchone()
    conn.commit()
    return dict(row) if row is not None else None


def decide_draft(  # noqa: PLR0913
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    draft_id: uuid.UUID,
    decision: str,
    user_id: uuid.UUID,
    decided_at: datetime,
    note: str | None = None,
) -> dict[str, Any] | None:
    """Atomically transition draft from 'pass' to 'approved'/'declined' (F15 AC3, AC4)."""
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            UPDATE drafts
            SET status = %(decision)s,
                decided_by = %(user_id)s,
                decided_at = %(decided_at)s,
                decision_note = %(note)s
            WHERE workspace_id = %(workspace_id)s
              AND id = %(draft_id)s
              AND status = 'pass'
            RETURNING workspace_id, id, brief_id, revision, status,
                      prompt_version, schema_version, payload,
                      decision_note, decided_by, decided_at, created_at
            """,
            {
                "workspace_id": workspace_id,
                "draft_id": draft_id,
                "decision": decision,
                "user_id": user_id,
                "decided_at": decided_at,
                "note": note,
            },
        )
        row = cur.fetchone()
        return dict(row) if row is not None else None


EDITABLE_DRAFT_STATUSES = ("draft", "pass", "revision", "reject")


def update_draft_payload(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    draft_id: uuid.UUID,
    changes: dict[str, Any],
    expected_body_md: str | None = None,
) -> dict[str, Any] | None:
    """Merge `changes` into the payload of the latest editable revision; status returns to 'draft'.

    The merge runs in SQL (`payload || changes`), so a concurrent slot update is not overwritten.
    With `expected_body_md`, the row is saved only while its body is still that text.
    """
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            UPDATE drafts AS d
            SET payload = d.payload || %(changes)s, status = 'draft'
            WHERE d.workspace_id = %(workspace_id)s
              AND d.id = %(draft_id)s
              AND d.status = ANY(%(editable)s)
              AND (%(expected_body)s::text IS NULL OR d.payload->>'body_md' = %(expected_body)s)
              AND d.revision = (
                  SELECT max(revision) FROM drafts
                  WHERE workspace_id = d.workspace_id AND brief_id = d.brief_id
              )
            RETURNING workspace_id, id, brief_id, revision, status,
                      prompt_version, schema_version, payload,
                      decision_note, decided_by, decided_at, created_at
            """,
            {
                "workspace_id": workspace_id,
                "draft_id": draft_id,
                "changes": Jsonb(changes),
                "editable": list(EDITABLE_DRAFT_STATUSES),
                "expected_body": expected_body_md,
            },
        )
        row = cur.fetchone()
        return dict(row) if row is not None else None


def update_image_slot_payload(  # noqa: PLR0913
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    draft_id: uuid.UUID,
    slot_id: str,
    changes: dict[str, Any],
    expected_status: str,
    allowed_statuses: tuple[str, ...],
    reset_status: bool,
) -> dict[str, Any] | None:
    """Merge `changes` into one image slot in SQL on the latest revision, guarded by status.

    `jsonb_set` writes only that array element, so a concurrent body edit is not overwritten.
    """
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            UPDATE drafts AS d
            SET payload = jsonb_set(
                    d.payload,
                    ARRAY['image_slots', (s.pos - 1)::text],
                    (d.payload -> 'image_slots' -> (s.pos::int - 1)) || %(changes)s
                ),
                status = CASE WHEN %(reset)s THEN 'draft' ELSE d.status END
            FROM (
                SELECT e.pos
                FROM drafts AS x
                CROSS JOIN LATERAL jsonb_array_elements(x.payload -> 'image_slots')
                    WITH ORDINALITY AS e(slot, pos)
                WHERE x.workspace_id = %(workspace_id)s
                  AND x.id = %(draft_id)s
                  AND e.slot ->> 'id' = %(slot_id)s
                ORDER BY e.pos
                LIMIT 1
            ) AS s
            WHERE d.workspace_id = %(workspace_id)s
              AND d.id = %(draft_id)s
              AND d.status = %(expected)s
              AND d.status = ANY(%(allowed)s)
              AND d.payload -> 'image_slots' -> (s.pos::int - 1) ->> 'id' = %(slot_id)s
              AND d.revision = (
                  SELECT max(revision) FROM drafts
                  WHERE workspace_id = d.workspace_id AND brief_id = d.brief_id
              )
            RETURNING d.workspace_id, d.id, d.brief_id, d.revision, d.status,
                      d.prompt_version, d.schema_version, d.payload,
                      d.decision_note, d.decided_by, d.decided_at, d.created_at
            """,
            {
                "workspace_id": workspace_id,
                "draft_id": draft_id,
                "slot_id": slot_id,
                "changes": Jsonb(changes),
                "expected": expected_status,
                "allowed": list(allowed_statuses),
                "reset": reset_status,
            },
        )
        row = cur.fetchone()
        return dict(row) if row is not None else None


def mark_draft_published(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    draft_id: uuid.UUID,
) -> dict[str, Any] | None:
    """Transition an approved or published draft to 'published' within caller transaction."""
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            UPDATE drafts
            SET status = 'published'
            WHERE workspace_id = %(workspace_id)s
              AND id = %(draft_id)s
              AND status IN ('approved', 'published')
            RETURNING workspace_id, id, brief_id, revision, status,
                      prompt_version, schema_version, payload,
                      decision_note, decided_by, decided_at, created_at
            """,
            {"workspace_id": workspace_id, "draft_id": draft_id},
        )
        row = cur.fetchone()
        return dict(row) if row is not None else None


def count_ideas_awaiting_review(conn: psycopg.Connection[Any], *, workspace_id: uuid.UUID) -> int:
    """Count ideas whose latest draft (same order as `list_draft_queue`) awaits review."""
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT count(*) FROM (
              SELECT DISTINCT ON (b.opportunity_id) d.status
              FROM drafts d
              JOIN briefs b
                ON b.workspace_id = d.workspace_id AND b.id = d.brief_id
              WHERE d.workspace_id = %(workspace_id)s
              ORDER BY b.opportunity_id, b.version DESC, d.revision DESC, d.created_at DESC
            ) latest
            WHERE latest.status = 'pass'
            """,
            {"workspace_id": workspace_id},
        )
        row = cur.fetchone()
    return int(row[0]) if row else 0


def list_drafts_for_review(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    statuses: tuple[str, ...] = ("pass", "approved", "declined", "published"),
) -> list[dict[str, Any]]:
    """List reviewable or decided drafts joined with brief, run, campaign, and quality."""
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            SELECT d.workspace_id, d.id, d.brief_id, d.revision, d.status,
                   d.prompt_version, d.schema_version, d.payload,
                   d.decision_note, d.decided_by, d.decided_at, d.created_at,
                   b.opportunity_id, b.version AS brief_version,
                   o.run_id,
                   run.campaign_id,
                   c.name AS campaign_name, c.locale AS campaign_locale,
                   qr.verdict AS quality_verdict, qr.score AS quality_score,
                   qr.findings AS quality_findings, qr.checks AS quality_checks,
                   qr.evaluator_model
            FROM drafts d
            JOIN briefs b
              ON b.workspace_id = d.workspace_id AND b.id = d.brief_id
            JOIN opportunities o
              ON o.workspace_id = b.workspace_id AND o.id = b.opportunity_id
            JOIN runs run
              ON run.workspace_id = o.workspace_id AND run.id = o.run_id
            JOIN campaigns c
              ON c.workspace_id = run.workspace_id AND c.id = run.campaign_id
            LEFT JOIN quality_reports qr
              ON qr.workspace_id = d.workspace_id AND qr.draft_id = d.id
            WHERE d.workspace_id = %(workspace_id)s
              AND d.status = ANY(%(statuses)s)
            ORDER BY (d.status = 'pass') DESC,
                     COALESCE(d.decided_at, d.created_at) DESC,
                     d.revision DESC
            """,
            {"workspace_id": workspace_id, "statuses": list(statuses)},
        )
        return [dict(r) for r in cur.fetchall()]


def list_draft_queue(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    limit: int,
    per_status: int,
) -> list[dict[str, Any]]:
    """Return the Studio list rows: one draft per idea, in list order.

    An idea's draft is the highest brief version, then highest revision, then newest. Drafts
    that need action come first, waiting drafts before the rest of them, newest first, with the
    id as the last key. ``card_status`` is the status that Studio shows (``sent_draft`` for a
    draft-mode publication; a live publication wins over a draft-mode one) and ``status_count``
    counts all drafts of it.

    Only these rows come back: the first ``limit``, the first ``per_status`` of each status, and
    each waiting draft with no ``draft.awaiting_approval`` event yet (``unannounced``).
    """
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            WITH latest AS (
              SELECT DISTINCT ON (b.opportunity_id)
                     d.id, d.brief_id, d.revision, d.status, d.created_at, d.decided_at,
                     b.opportunity_id
              FROM drafts d
              JOIN briefs b
                ON b.workspace_id = d.workspace_id AND b.id = d.brief_id
              WHERE d.workspace_id = %(workspace_id)s
              ORDER BY b.opportunity_id, b.version DESC, d.revision DESC, d.created_at DESC
            ),
            shown AS (
              SELECT l.*,
                     pp.mode AS publication_mode, pp.destination AS publication_destination,
                     CASE WHEN l.status = 'published' AND pp.mode = 'draft'
                          THEN 'sent_draft' ELSE l.status END AS card_status,
                     l.status = 'pass' AND NOT EXISTS (
                       SELECT 1
                       FROM events e
                       WHERE e.workspace_id = %(workspace_id)s
                         AND e.entity_type = 'draft' AND e.entity_id = l.id
                         AND e.type = 'draft.awaiting_approval'
                     ) AS unannounced,
                     row_number() OVER (
                       ORDER BY (l.status IN
                                  ('draft', 'evaluating', 'revision', 'reject', 'pass')) DESC,
                                (l.status = 'pass') DESC,
                                COALESCE(l.decided_at, l.created_at) DESC,
                                l.revision DESC, l.id
                     ) AS position
              FROM latest l
              LEFT JOIN LATERAL (
                SELECT p.mode, p.destination
                FROM publications p
                WHERE p.workspace_id = %(workspace_id)s AND p.draft_id = l.id
                  AND p.status = 'published'
                ORDER BY (p.mode IS DISTINCT FROM 'draft') DESC, p.published_at DESC NULLS LAST
                LIMIT 1
              ) pp ON true
            ),
            ranked AS (
              SELECT shown.*,
                     row_number() OVER (PARTITION BY card_status ORDER BY position)
                       AS status_position,
                     count(*) OVER (PARTITION BY card_status) AS status_count
              FROM shown
            )
            SELECT r.*, d.payload->>'title' AS title, o.run_id,
                   qr.verdict AS quality_verdict, qr.score AS quality_score
            FROM ranked r
            JOIN drafts d
              ON d.workspace_id = %(workspace_id)s AND d.id = r.id
            JOIN opportunities o
              ON o.workspace_id = %(workspace_id)s AND o.id = r.opportunity_id
            LEFT JOIN quality_reports qr
              ON qr.workspace_id = %(workspace_id)s AND qr.draft_id = r.id
            WHERE r.position <= %(limit)s OR r.status_position <= %(per_status)s OR r.unannounced
            ORDER BY r.position
            """,
            {"workspace_id": workspace_id, "limit": limit, "per_status": per_status},
        )
        return [dict(r) for r in cur.fetchall()]


def list_latest_drafts_for_run(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    run_id: uuid.UUID,
) -> dict[uuid.UUID, dict[str, Any]]:
    """Return the latest draft revision keyed by opportunity_id for all opps in a run."""
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            SELECT DISTINCT ON (b.opportunity_id)
                   b.opportunity_id,
                   d.workspace_id, d.id, d.brief_id, d.revision, d.status,
                   d.prompt_version, d.schema_version, d.payload,
                   d.decision_note, d.decided_by, d.decided_at, d.created_at
            FROM drafts d
            JOIN briefs b
              ON b.workspace_id = d.workspace_id AND b.id = d.brief_id
            JOIN opportunities o
              ON o.workspace_id = b.workspace_id AND o.id = b.opportunity_id
            WHERE d.workspace_id = %(workspace_id)s
              AND o.workspace_id = %(workspace_id)s
              AND o.run_id = %(run_id)s
            ORDER BY b.opportunity_id, d.revision DESC, d.created_at DESC
            """,
            {"workspace_id": workspace_id, "run_id": run_id},
        )
        return {uuid.UUID(str(r["opportunity_id"])): dict(r) for r in cur.fetchall()}


def list_draft_revision_history_for_opportunity(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    opportunity_id: uuid.UUID,
) -> list[dict[str, Any]]:
    """List all draft revisions and quality outcomes across brief versions for an opportunity."""
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            SELECT d.id, d.brief_id, d.revision, d.status,
                   d.prompt_version, d.created_at,
                   d.payload->>'title' AS title,
                   b.version AS brief_version,
                   qr.verdict AS quality_verdict, qr.score AS quality_score,
                   qr.findings AS quality_findings,
                   qr.evaluator_model
            FROM drafts d
            JOIN briefs b
              ON b.workspace_id = d.workspace_id AND b.id = d.brief_id
            LEFT JOIN quality_reports qr
              ON qr.workspace_id = d.workspace_id AND qr.draft_id = d.id
            WHERE d.workspace_id = %(workspace_id)s
              AND b.opportunity_id = %(opportunity_id)s
            ORDER BY d.revision ASC, d.created_at ASC
            """,
            {"workspace_id": workspace_id, "opportunity_id": opportunity_id},
        )
        return [dict(r) for r in cur.fetchall()]


def get_run_usage_breakdown(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    run_id: uuid.UUID,
) -> list[dict[str, Any]]:
    """Aggregate usage_ledger cost, calls, and tokens per stage for a run."""
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            SELECT stage,
                   COUNT(*) AS calls,
                   COALESCE(SUM(input_tokens), 0) AS input_tokens,
                   COALESCE(SUM(output_tokens), 0) AS output_tokens,
                   COALESCE(SUM(cached_tokens), 0) AS cached_tokens,
                   COALESCE(SUM(units), 0) AS units,
                   COALESCE(SUM(cost_usd), 0.000000) AS cost_usd
            FROM usage_ledger
            WHERE workspace_id = %(workspace_id)s
              AND run_id = %(run_id)s
            GROUP BY stage
            ORDER BY MIN(created_at) ASC, stage ASC
            """,
            {"workspace_id": workspace_id, "run_id": run_id},
        )
        rows: list[dict[str, Any]] = []
        for r in cur.fetchall():
            row = dict(r)
            row["cost_usd"] = Decimal(str(row["cost_usd"]))
            rows.append(row)
        return rows


def get_current_db_role(conn: psycopg.Connection[Any]) -> str:
    """Return the active PostgreSQL role name (`current_user`)."""
    with conn.cursor() as cur:
        cur.execute("SELECT current_user")
        row = cur.fetchone()
        return str(row[0]) if row is not None else ""


def insert_ai_proposal(  # noqa: PLR0913
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    draft_id: uuid.UUID,
    proposed_by: uuid.UUID,
    base_revision: int,
    base_body_sha256: str,
    body_md: str,
    title: str | None,
    meta_description: str | None,
    note: str | None,
    kind: str = "draft_edit",
    slot_id: str | None = None,
) -> dict[str, Any]:
    """Store a pending open-chat proposal for a draft of the workspace (M18-06 S15, S8c)."""
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            INSERT INTO ai_proposals (workspace_id, draft_id, proposed_by, base_revision,
                                      base_body_sha256, body_md, title, meta_description, note,
                                      kind, slot_id)
            VALUES (%(workspace_id)s, %(draft_id)s, %(proposed_by)s, %(base_revision)s,
                    %(base_body_sha256)s, %(body_md)s, %(title)s, %(meta_description)s, %(note)s,
                    %(kind)s, %(slot_id)s)
            RETURNING *
            """,
            {
                "workspace_id": workspace_id,
                "draft_id": draft_id,
                "proposed_by": proposed_by,
                "base_revision": base_revision,
                "base_body_sha256": base_body_sha256,
                "body_md": body_md,
                "title": title,
                "meta_description": meta_description,
                "note": note,
                "kind": kind,
                "slot_id": slot_id,
            },
        )
        row = cur.fetchone()
        if row is None:  # pragma: no cover
            msg = "ai_proposals insert returned no row"
            raise RuntimeError(msg)
        return dict(row)


def list_pending_ai_proposals(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    draft_id: uuid.UUID,
) -> list[dict[str, Any]]:
    """Pending proposals of one draft, oldest first."""
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            SELECT * FROM ai_proposals
            WHERE workspace_id = %(workspace_id)s AND draft_id = %(draft_id)s
              AND status = 'pending'
            ORDER BY created_at, id
            """,
            {"workspace_id": workspace_id, "draft_id": draft_id},
        )
        return [dict(r) for r in cur.fetchall()]


def get_ai_proposal_for_update(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    draft_id: uuid.UUID,
    proposal_id: uuid.UUID,
) -> dict[str, Any] | None:
    """Lock one proposal of this workspace and draft; any other pair finds nothing."""
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            SELECT * FROM ai_proposals
            WHERE workspace_id = %(workspace_id)s AND draft_id = %(draft_id)s
              AND id = %(proposal_id)s
            FOR UPDATE
            """,
            {"workspace_id": workspace_id, "draft_id": draft_id, "proposal_id": proposal_id},
        )
        row = cur.fetchone()
        return dict(row) if row is not None else None


def lock_draft(
    conn: psycopg.Connection[Any], *, workspace_id: uuid.UUID, draft_id: uuid.UUID
) -> None:
    """Row-lock a draft until the transaction ends, so a save cannot slip in between."""
    conn.execute(
        "SELECT 1 FROM drafts WHERE workspace_id = %(workspace_id)s AND id = %(draft_id)s"
        " FOR NO KEY UPDATE",  # #207: blocks saves, not proposal INSERTs (FK KEY SHARE)
        {"workspace_id": workspace_id, "draft_id": draft_id},
    )


def decide_ai_proposal(  # noqa: PLR0913
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    draft_id: uuid.UUID,
    proposal_id: uuid.UUID,
    status: str,
    decided_by: uuid.UUID,
) -> dict[str, Any] | None:
    """Move a pending proposal to accepted or discarded; None when it was already decided."""
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            UPDATE ai_proposals
            SET status = %(status)s, decided_by = %(decided_by)s, decided_at = now()
            WHERE workspace_id = %(workspace_id)s AND draft_id = %(draft_id)s
              AND id = %(proposal_id)s AND status = 'pending'
            RETURNING *
            """,
            {
                "workspace_id": workspace_id,
                "draft_id": draft_id,
                "proposal_id": proposal_id,
                "status": status,
                "decided_by": decided_by,
            },
        )
        row = cur.fetchone()
        return dict(row) if row is not None else None


def purge_expired_data(
    conn: psycopg.Connection[Any],
    *,
    now: datetime,
    workspace_id: uuid.UUID | None = None,
) -> dict[str, int]:
    """Purge expired retention data per ADR-024 (F20 AC7).

    Windows relative to `now`:
      - `llm_payloads`: deleted after 90 days (`usage_ledger` metrics kept)
      - `documents.extracted_text`: set to NULL and `text_purged_at` stamped after 365 days
      - `webhook_deliveries` (`delivered` / `dead`): deleted after 30 days
      - `events`: deleted after 24 months (730 days)
      - `ai_proposals`: deleted after 90 days (the proposed text is a copy of AI output)
    """
    cutoff_llm = now - timedelta(days=90)
    cutoff_docs = now - timedelta(days=365)
    cutoff_deliveries = now - timedelta(days=30)
    cutoff_events = now - timedelta(days=730)

    with conn.transaction(), conn.cursor() as cur:
        cur.execute(
            """
            DELETE FROM ai_proposals
            WHERE (%(workspace_id)s::uuid IS NULL OR workspace_id = %(workspace_id)s)
              AND created_at < %(cutoff_llm)s
            """,
            {"workspace_id": workspace_id, "cutoff_llm": cutoff_llm},
        )
        proposals_deleted = cur.rowcount

        cur.execute(
            """
            DELETE FROM llm_payloads p
            USING usage_ledger u
            WHERE p.usage_id = u.id
              AND (%(workspace_id)s::uuid IS NULL OR u.workspace_id = %(workspace_id)s)
              AND u.created_at < %(cutoff_llm)s
            """,
            {"workspace_id": workspace_id, "cutoff_llm": cutoff_llm},
        )
        llm_deleted = cur.rowcount

        cur.execute(
            """
            UPDATE documents
            SET extracted_text = NULL,
                text_purged_at = %(now)s
            WHERE (%(workspace_id)s::uuid IS NULL OR workspace_id = %(workspace_id)s)
              AND fetched_at < %(cutoff_docs)s
              AND extracted_text IS NOT NULL
            """,
            {"workspace_id": workspace_id, "cutoff_docs": cutoff_docs, "now": now},
        )
        docs_purged = cur.rowcount

        cur.execute(
            """
            DELETE FROM webhook_deliveries
            WHERE (%(workspace_id)s::uuid IS NULL OR workspace_id = %(workspace_id)s)
              AND status IN ('delivered', 'dead')
              AND COALESCE(delivered_at, next_attempt_at) < %(cutoff_deliveries)s
            """,
            {"workspace_id": workspace_id, "cutoff_deliveries": cutoff_deliveries},
        )
        deliveries_deleted = cur.rowcount

        # Delete any remaining webhook_deliveries referencing events older than 24 months
        cur.execute(
            """
            DELETE FROM webhook_deliveries wd
            USING events e
            WHERE wd.event_id = e.id
              AND (%(workspace_id)s::uuid IS NULL OR wd.workspace_id = %(workspace_id)s)
              AND e.occurred_at < %(cutoff_events)s
            """,
            {"workspace_id": workspace_id, "cutoff_events": cutoff_events},
        )
        deliveries_deleted += cur.rowcount

        cur.execute(
            """
            DELETE FROM events
            WHERE (%(workspace_id)s::uuid IS NULL OR workspace_id = %(workspace_id)s)
              AND occurred_at < %(cutoff_events)s
            """,
            {"workspace_id": workspace_id, "cutoff_events": cutoff_events},
        )
        events_deleted = cur.rowcount

    return {
        "llm_payloads_deleted": llm_deleted,
        "documents_text_purged": docs_purged,
        "webhook_deliveries_deleted": deliveries_deleted,
        "events_deleted": events_deleted,
        "ai_proposals_deleted": proposals_deleted,
    }


def anonymise_user_record(
    conn: psycopg.Connection[Any],
    *,
    user_id: uuid.UUID,
) -> dict[str, Any]:
    """Anonymise a user's email and name, remove memberships, and scrub event PII (F20 AC8)."""
    anonymised_email = f"deleted-{user_id}@anonymised.invalid"
    with conn.transaction(), conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            DELETE FROM memberships
            WHERE user_id = %(user_id)s AND workspace_id IS NOT NULL
            """,
            {"user_id": user_id},
        )
        memberships_removed = cur.rowcount

        cur.execute(
            """
            UPDATE users
            SET email = %(anonymised_email)s,
                name = NULL
            WHERE id = %(user_id)s
            RETURNING id AS user_id, email, name, ui_locale, created_at, last_login_at
            """,
            {"user_id": user_id, "anonymised_email": anonymised_email},
        )
        updated_user = cur.fetchone()
        if updated_user is None:  # pragma: no cover
            msg = f"User {user_id} not found"
            raise ValueError(msg)

        cur.execute(
            """
            UPDATE ai_proposals SET note = NULL
            -- Erasure spans every workspace; the always-true predicate names workspace_id
            -- for the tenant-scope lint (tests/test_tenant_scoping.py).
            WHERE proposed_by = %(user_id)s AND note IS NOT NULL AND workspace_id IS NOT NULL
            """,
            {"user_id": user_id},
        )
        proposals_scrubbed = cur.rowcount

        cur.execute(
            "SELECT anonymise_user_events(%(user_id)s) AS scrubbed",
            {"user_id": user_id},
        )
        scrub_row = cur.fetchone()
        events_scrubbed = int(scrub_row["scrubbed"]) if scrub_row else 0

    return {
        "user_id": user_id,
        "anonymised_email": str(updated_user["email"]),
        "memberships_removed": memberships_removed,
        "events_scrubbed": events_scrubbed,
        "ai_proposals_scrubbed": proposals_scrubbed,
    }


def list_runs_with_usage_summary(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    campaign_id: uuid.UUID | None = None,
) -> list[dict[str, Any]]:
    """List runs with aggregated usage_ledger cost, calls, tokens, and published article counts."""
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            SELECT r.workspace_id,
                   r.id AS run_id,
                   r.campaign_id,
                   r.trigger,
                   r.status,
                   r.stage,
                   r.run_cap_usd,
                   COALESCE(u.ledger_cost_usd, r.cost_usd, 0.000000) AS cost_usd,
                   COALESCE(u.calls, 0) AS calls,
                   COALESCE(u.input_tokens, 0) AS input_tokens,
                   COALESCE(u.output_tokens, 0) AS output_tokens,
                   COALESCE(u.cached_tokens, 0) AS cached_tokens,
                   COALESCE(p.published_articles_count, 0) AS published_articles_count,
                   r.created_at,
                   r.started_at,
                   r.finished_at
            FROM runs r
            LEFT JOIN (
                SELECT workspace_id,
                       run_id,
                       COUNT(*) AS calls,
                       SUM(input_tokens) AS input_tokens,
                       SUM(output_tokens) AS output_tokens,
                       SUM(cached_tokens) AS cached_tokens,
                       SUM(cost_usd) AS ledger_cost_usd
                FROM usage_ledger
                WHERE workspace_id = %(workspace_id)s
                  AND run_id IS NOT NULL
                GROUP BY workspace_id, run_id
            ) u ON u.workspace_id = r.workspace_id AND u.run_id = r.id
            LEFT JOIN (
                SELECT o.workspace_id,
                       o.run_id,
                       COUNT(DISTINCT pub.draft_id) AS published_articles_count
                FROM publications pub
                JOIN drafts d ON d.workspace_id = pub.workspace_id AND d.id = pub.draft_id
                JOIN briefs b ON b.workspace_id = d.workspace_id AND b.id = d.brief_id
                JOIN opportunities o ON o.workspace_id = b.workspace_id AND o.id = b.opportunity_id
                WHERE pub.workspace_id = %(workspace_id)s
                  AND pub.status = 'published'
                GROUP BY o.workspace_id, o.run_id
            ) p ON p.workspace_id = r.workspace_id AND p.run_id = r.id
            WHERE r.workspace_id = %(workspace_id)s
              AND (%(campaign_id)s::uuid IS NULL OR r.campaign_id = %(campaign_id)s)
            ORDER BY r.created_at DESC
            """,
            {"workspace_id": workspace_id, "campaign_id": campaign_id},
        )
        rows: list[dict[str, Any]] = []
        for r in cur.fetchall():
            row = dict(r)
            row["cost_usd"] = Decimal(str(row["cost_usd"])).quantize(Decimal("0.000001"))
            row["run_cap_usd"] = Decimal(str(row["run_cap_usd"])).quantize(Decimal("0.01"))
            row["calls"] = int(row["calls"])
            row["input_tokens"] = int(row["input_tokens"])
            row["output_tokens"] = int(row["output_tokens"])
            row["cached_tokens"] = int(row["cached_tokens"])
            row["published_articles_count"] = int(row["published_articles_count"])
            rows.append(row)
        return rows


def list_published_articles_with_costs(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    campaign_id: uuid.UUID | None = None,
) -> list[dict[str, Any]]:
    """List published draft articles linked to their originating run (F17 AC5, AC6)."""
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            SELECT DISTINCT ON (pub.draft_id)
                   pub.workspace_id,
                   pub.id AS publication_id,
                   pub.draft_id,
                   o.run_id,
                   r.campaign_id,
                   COALESCE(d.payload->>'title', pub.title) AS title,
                   COALESCE(d.payload->>'slug', '') AS slug,
                   pub.destination,
                   pub.mode,
                   pub.external_id,
                   pub.url,
                   pub.published_at,
                   pub.created_at
            FROM publications pub
            JOIN drafts d ON d.workspace_id = pub.workspace_id AND d.id = pub.draft_id
            JOIN briefs b ON b.workspace_id = d.workspace_id AND b.id = d.brief_id
            JOIN opportunities o ON o.workspace_id = b.workspace_id AND o.id = b.opportunity_id
            JOIN runs r ON r.workspace_id = o.workspace_id AND r.id = o.run_id
            WHERE pub.workspace_id = %(workspace_id)s
              AND pub.status = 'published'
              AND (%(campaign_id)s::uuid IS NULL OR r.campaign_id = %(campaign_id)s)
            ORDER BY pub.draft_id, pub.published_at DESC NULLS LAST, pub.created_at DESC
            """,
            {"workspace_id": workspace_id, "campaign_id": campaign_id},
        )
        return [dict(r) for r in cur.fetchall()]


def _to_json_dict(item: Any) -> dict[str, Any]:
    if hasattr(item, "model_dump"):
        return dict(item.model_dump(mode="json"))
    return dict(item)


def insert_site_audit(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    report: Any,
) -> uuid.UUID:
    """Persist a bounded crawl or site audit report scoped to workspace_id."""
    payload = _to_json_dict(report)
    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO site_audits (
                workspace_id, start_url, pages_crawled, max_pages, overall_score, grade, payload
            )
            VALUES (
                %(workspace_id)s, %(start_url)s, %(pages_crawled)s, %(max_pages)s,
                %(overall_score)s, %(grade)s, %(payload)s
            )
            RETURNING id
            """,
            {
                "workspace_id": workspace_id,
                "start_url": str(payload.get("start_url", "")),
                "pages_crawled": int(payload.get("pages_crawled", 0)),
                "max_pages": int(payload.get("max_pages", 20)),
                "overall_score": Decimal(str(payload.get("overall_score", 0.0))),
                "grade": str(payload.get("grade", "F")),
                "payload": Jsonb(payload),
            },
        )
        row = cur.fetchone()
        if row is None:  # pragma: no cover
            msg = "Failed to insert site_audits row"
            raise RuntimeError(msg)
        return uuid.UUID(str(row[0]))


def insert_audit_page(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    page: Any,
    site_audit_id: uuid.UUID | None = None,
) -> uuid.UUID:
    """Persist a single PageAuditReport row scoped to workspace_id."""
    payload = _to_json_dict(page)
    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO audit_pages (
                workspace_id, site_audit_id, url, status_code, overall_score, grade, payload
            )
            VALUES (
                %(workspace_id)s, %(site_audit_id)s, %(url)s, %(status_code)s,
                %(overall_score)s, %(grade)s, %(payload)s
            )
            RETURNING id
            """,
            {
                "workspace_id": workspace_id,
                "site_audit_id": site_audit_id,
                "url": str(payload.get("url", "")),
                "status_code": int(payload.get("status_code", 0)),
                "overall_score": Decimal(str(payload.get("overall_score", 0.0))),
                "grade": str(payload.get("grade", "F")),
                "payload": Jsonb(payload),
            },
        )
        row = cur.fetchone()
        if row is None:  # pragma: no cover
            msg = "Failed to insert audit_pages row"
            raise RuntimeError(msg)
        return uuid.UUID(str(row[0]))


def list_site_audits(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    limit: int = 20,
) -> list[dict[str, Any]]:
    """List recent workspace site audits ordered newest first."""
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            SELECT id, workspace_id, start_url, pages_crawled, max_pages,
                   overall_score, grade, payload, created_at
            FROM site_audits
            WHERE workspace_id = %(workspace_id)s
            ORDER BY created_at DESC
            LIMIT %(limit)s
            """,
            {"workspace_id": workspace_id, "limit": limit},
        )
        return [dict(r) for r in cur.fetchall()]


def get_gsc_inspection_cache(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    site_url: str,
    inspected_url: str,
    max_age_hours: int = 12,
) -> dict[str, Any] | None:
    """Return cached Google URL Inspection response if fetched within max_age_hours."""
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            SELECT payload, fetched_at
            FROM gsc_url_inspection_cache
            WHERE workspace_id = %(workspace_id)s
              AND site_url = %(site_url)s
              AND inspected_url = %(inspected_url)s
              AND fetched_at >= NOW() - (%(max_age_hours)s || ' hours')::interval
            """,
            {
                "workspace_id": workspace_id,
                "site_url": site_url,
                "inspected_url": inspected_url,
                "max_age_hours": max_age_hours,
            },
        )
        row = cur.fetchone()
        if row is None:
            return None
        payload = row["payload"]
        return dict(payload) if isinstance(payload, dict) else None


def upsert_gsc_inspection_cache(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    site_url: str,
    inspected_url: str,
    payload: dict[str, Any],
) -> None:
    """Upsert workspace_id GSC URL inspection cache entry."""
    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO gsc_url_inspection_cache (
                workspace_id, site_url, inspected_url, payload, fetched_at
            )
            VALUES (%(workspace_id)s, %(site_url)s, %(inspected_url)s, %(payload)s, NOW())
            ON CONFLICT (workspace_id, site_url, inspected_url)
            DO UPDATE SET
                payload = EXCLUDED.payload,
                fetched_at = EXCLUDED.fetched_at
            """,
            {
                "workspace_id": workspace_id,
                "site_url": site_url,
                "inspected_url": inspected_url,
                "payload": Jsonb(payload),
            },
        )


def upsert_url_monitor(  # noqa: PLR0913
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    url: str,
    schedule_cron: str = "0 9 * * *",
    score_drop_threshold: float = 5.0,
    tls_expiry_warn_days: int = 14,
) -> uuid.UUID:
    """Create or refresh a workspace_id route monitor row and return its UUID."""
    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO url_monitors (
                workspace_id, url, schedule_cron, score_drop_threshold, tls_expiry_warn_days
            )
            VALUES (
                %(workspace_id)s, %(url)s, %(schedule_cron)s,
                %(score_drop_threshold)s, %(tls_expiry_warn_days)s
            )
            ON CONFLICT (workspace_id, url)
            DO UPDATE SET
                schedule_cron = EXCLUDED.schedule_cron,
                score_drop_threshold = EXCLUDED.score_drop_threshold,
                tls_expiry_warn_days = EXCLUDED.tls_expiry_warn_days
            RETURNING id
            """,
            {
                "workspace_id": workspace_id,
                "url": url,
                "schedule_cron": schedule_cron,
                "score_drop_threshold": Decimal(str(score_drop_threshold)),
                "tls_expiry_warn_days": tls_expiry_warn_days,
            },
        )
        row = cur.fetchone()
        if row is None:  # pragma: no cover
            msg = "Failed to upsert url_monitors row"
            raise RuntimeError(msg)
        return uuid.UUID(str(row[0]))


def list_url_monitors(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
) -> list[dict[str, Any]]:
    """List scheduled route monitors for workspace_id."""
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            SELECT id, workspace_id, url, schedule_cron, score_drop_threshold,
                   tls_expiry_warn_days, last_score, last_checks,
                   last_tls_days_left, last_status, last_checked_at
            FROM url_monitors
            WHERE workspace_id = %(workspace_id)s
            ORDER BY created_at ASC
            """,
            {"workspace_id": workspace_id},
        )
        return [dict(r) for r in cur.fetchall()]


def update_url_monitor_result(  # noqa: PLR0913
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    monitor_id: uuid.UUID,
    last_score: float | None,
    last_checks: list[dict[str, Any]] | None,
    last_tls_days_left: int | None,
    last_status: str,
) -> None:
    """Save latest route monitor audit snapshot for workspace_id."""
    with conn.cursor() as cur:
        cur.execute(
            """
            UPDATE url_monitors
            SET last_score = %(last_score)s,
                last_checks = %(last_checks)s,
                last_tls_days_left = %(last_tls_days_left)s,
                last_status = %(last_status)s,
                last_checked_at = NOW()
            WHERE workspace_id = %(workspace_id)s AND id = %(monitor_id)s
            """,
            {
                "workspace_id": workspace_id,
                "monitor_id": monitor_id,
                "last_score": Decimal(str(last_score)) if last_score is not None else None,
                "last_checks": Jsonb(last_checks) if last_checks is not None else None,
                "last_tls_days_left": last_tls_days_left,
                "last_status": last_status,
            },
        )


def insert_keyword_ranking(  # noqa: PLR0913
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    keyword: str,
    domain: str,
    locale: str = "pt-BR",
    market: str = "BR",
    position: int | None,
    previous_position: int | None,
    ranking_url: str | None,
    provider: str,
) -> uuid.UUID:
    """Record a keyword ranking history snapshot for workspace_id."""
    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO keyword_rankings (
                workspace_id, keyword, domain, locale, market,
                position, previous_position, ranking_url, provider
            )
            VALUES (
                %(workspace_id)s, %(keyword)s, %(domain)s, %(locale)s, %(market)s,
                %(position)s, %(previous_position)s, %(ranking_url)s, %(provider)s
            )
            RETURNING id
            """,
            {
                "workspace_id": workspace_id,
                "keyword": keyword,
                "domain": domain,
                "locale": locale,
                "market": market,
                "position": position,
                "previous_position": previous_position,
                "ranking_url": ranking_url,
                "provider": provider,
            },
        )
        row = cur.fetchone()
        if row is None:  # pragma: no cover
            msg = "Failed to insert keyword_rankings row"
            raise RuntimeError(msg)
        return uuid.UUID(str(row[0]))


def get_latest_run_event_payload(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    run_id: uuid.UUID,
    event_type: str,
) -> dict[str, Any] | None:
    """Return the most recent event payload for a run scoped to workspace_id."""
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            SELECT payload
            FROM events
            WHERE workspace_id = %(workspace_id)s
              AND type = %(event_type)s
              AND entity_id = %(run_id)s
            ORDER BY occurred_at DESC
            LIMIT 1
            """,
            {
                "workspace_id": workspace_id,
                "event_type": event_type,
                "run_id": run_id,
            },
        )
        row = cur.fetchone()
    if not row or not isinstance(row.get("payload"), dict):
        return None
    return dict(row["payload"])


def find_rejected_story_match(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    title: str,
    canonical_url: str | None = None,
    threshold: float = 0.60,
) -> bool:
    """Return True if workspace has a previously rejected/declined story matching title or URL."""
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT 1
            FROM opportunities prev_o
            JOIN research_records prev_r
              ON prev_o.record_id = prev_r.id
             AND prev_o.workspace_id = prev_r.workspace_id
            JOIN documents prev_d
              ON prev_r.document_id = prev_d.id
             AND prev_r.workspace_id = prev_d.workspace_id
            WHERE prev_o.workspace_id = %(workspace_id)s
              AND (
                  prev_o.status = 'rejected'
                  OR EXISTS (
                      SELECT 1 FROM briefs prev_b
                      JOIN drafts prev_d_draft
                        ON prev_d_draft.workspace_id = prev_b.workspace_id
                       AND prev_d_draft.brief_id = prev_b.id
                      WHERE prev_b.workspace_id = prev_o.workspace_id
                        AND prev_b.opportunity_id = prev_o.id
                        AND prev_d_draft.status = 'declined'
                  )
              )
              AND (
                  (%(canonical_url)s::text IS NOT NULL
                   AND prev_d.canonical_url = %(canonical_url)s)
                  OR (%(title)s::text <> ''
                      AND similarity(prev_d.title, %(title)s) >= %(threshold)s)
              )
            LIMIT 1
            """,
            {
                "workspace_id": workspace_id,
                "title": title,
                "canonical_url": canonical_url,
                "threshold": threshold,
            },
        )
        return cur.fetchone() is not None


def list_keyword_rankings(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    domain: str | None = None,
    keyword: str | None = None,
    limit: int = 50,
) -> list[dict[str, Any]]:
    """Fetch recent keyword ranking history snapshots for workspace_id."""
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            SELECT id, workspace_id, keyword, domain, locale, market,
                   position, previous_position, ranking_url, provider, checked_at
            FROM keyword_rankings
            WHERE workspace_id = %(workspace_id)s
              AND (%(domain)s::text IS NULL OR domain = %(domain)s)
              AND (%(keyword)s::text IS NULL OR keyword = %(keyword)s)
            ORDER BY checked_at DESC
            LIMIT %(limit)s
            """,
            {
                "workspace_id": workspace_id,
                "domain": domain,
                "keyword": keyword,
                "limit": limit,
            },
        )
        return [dict(r) for r in cur.fetchall()]
