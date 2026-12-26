"""Service layer for the Content Intelligence Engine (ADR-009, ADR-014).

Sole entry point for UI, CLI and future API. Enforces authorization
and emits audit events.
"""

from __future__ import annotations

import base64
import contextlib
import functools
import hashlib
import inspect
import json
import math
import os
import re
import secrets
import time
import uuid
import xml.etree.ElementTree as ET
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any, cast, get_args
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import psycopg
import yaml
from cryptography.fernet import InvalidToken
from pydantic import BaseModel, SecretStr

from engine import budget, capabilities, config, db, events, passwords, safe_http, sitemap, webhooks
from engine.audit import audit_url as _run_url_audit_core
from engine.config import UnknownBriefFormatError as UnknownBriefFormatError
from engine.contracts import (
    NOT_FETCHED,
    BrandProfile,
    CampaignConfig,
    ContentDraft,
    CrawlConfig,
    DraftClaim,
    ImagePromptProposal,
    ImageSlot,
    PublishedContent,
    PublishError,
    PublishRequest,
    ResearchDepth,
    ResearchRecord,
    WorkspaceRole,
    normalize_workspace_role,
)
from engine.crawl import crawl_site as _run_site_crawl_core
from engine.integrations.config import (
    INHERITABLE_PORTS,
    _get_fernet_instance,
    _resolve_keys,
    decrypt_secrets,
    effective_integration,
    encrypt_secrets,
    mask_secrets,
    plugin_config,
)
from engine.integrations.credentials import (
    checked_secrets,
    secret_fields,
    split_credentials,
    split_row,
    untyped_credentials,
    validate_settings,
)
from engine.integrations.ports import (
    ExtractorPort,
    FeedSourcePort,
    KeywordProviderPort,
    LLMPort,
    NewsSearchPort,
    PublisherPort,
)
from engine.integrations.registry import (
    DEFAULT_SUPPORTED_LOCALES,
    PORTS,
    IntegrationMisconfigured,
    IntegrationMissing,
    UnsupportedLocale,
    discover_plugins,
    get_plugin,
)
from engine.observability import _is_sensitive_key


def _execute_require_member(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
) -> str:
    membership = db.get_membership(conn, workspace_id=workspace_id, user_id=user_id)
    if membership is None:
        msg = f"User {user_id} is not a member of workspace {workspace_id}"
        raise PermissionError(msg)
    return str(membership["role"])


def require_member(
    conn: psycopg.Connection[Any] | None = None,
    *,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
) -> str:
    """Ensure user is a member of the workspace, returning their role.

    Raises PermissionError if the user has no membership in the workspace.
    """
    if conn is not None:
        return _execute_require_member(conn, workspace_id=workspace_id, user_id=user_id)
    with db.get_connection() as managed_conn:
        return _execute_require_member(managed_conn, workspace_id=workspace_id, user_id=user_id)


def _execute_require_role(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
    allowed_roles: Sequence[str],
    action: str = "performing this action",
) -> WorkspaceRole:
    raw_role = _execute_require_member(conn, workspace_id=workspace_id, user_id=user_id)
    norm_role = normalize_workspace_role(raw_role)
    if norm_role not in allowed_roles:
        msg = f"User {user_id} with role '{raw_role}' is forbidden from {action}"
        raise PermissionError(msg)
    return norm_role


_READ: tuple[WorkspaceRole, ...] = ("admin", "editor", "viewer")
_WRITE: tuple[WorkspaceRole, ...] = ("admin", "editor")
_ADMIN: tuple[WorkspaceRole, ...] = ("admin",)

# H1-02 / ADR-037: single source of truth for workspace authorization. Every public
# service taking `workspace_id` and an acting user has exactly one entry; the contract
# test in tests/test_h1_02_rbac_action_policy.py enforces completeness and deny-first.
ACTION_ROLES: dict[str, tuple[WorkspaceRole, ...]] = {
    **dict.fromkeys(
        (
            "build_ai_action",
            "cost_summary",
            "create_user_mcp_token",
            "current_brand",
            "estimate_campaign_cost",
            "export_brand_fixture_yaml",
            "get_active_campaign",
            "get_draft",
            "get_draft_review_bundle",
            "get_enabled_capabilities",
            "get_latest_brief",
            "get_brief_for_idea",
            "get_draft_brief_ref",
            "build_brief_ai_action",
            "preview_write_draft",
            "get_latest_draft",
            "get_run",
            "get_weekly_report_resource",
            "get_workspace_for_member",
            "get_workspace_status",
            "list_briefs",
            "list_deliveries",
            "list_draft_claims",
            "list_draft_queue",
            "list_draft_reviews",
            "list_ai_proposals",
            "list_drafts",
            "list_integrations",
            "list_publications",
            "list_runs",
            "list_sources",
            "list_subscriptions",
            "list_topics_for_approval",
            "list_user_mcp_tokens",
            "list_workspace_members",
            "preview_verify_claims",
            "revoke_user_mcp_token",
        ),
        _READ,
    ),
    **dict.fromkeys(
        (
            "accept_ai_proposal",
            "adapt_draft_for_workspace",
            "bulk_reject_topics",
            "discard_ai_proposal",
            "decide_draft",
            "edit_draft",
            "decide_topic",
            "evaluate_and_route_draft",
            "evaluate_draft",
            "evaluate_mcp_draft",
            "execute_run_pipeline",
            "generate_brief",
            "generate_mcp_draft",
            "get_or_create_mcp_brief",
            "import_external_draft",
            "ingest_external_research",
            "produce_and_evaluate_draft",
            "propose_draft_edit",
            "publish_draft",
            "rerun_stage",
            "run_ai_action",
            "run_brief_ai_action",
            "retry_publication",
            "revise_brief",
            "revise_draft",
            "run_mcp_research",
            "run_now",
            "run_site_crawl",
            "run_url_audit",
            "score_mcp_topics",
            "update_image_slot",
            "verify_claims",
            "write_brief_draft",
            "write_draft",
        ),
        _WRITE,
    ),
    **dict.fromkeys(
        (
            "apply_integration_preset",
            "autoseed_from_url",
            "clear_integration_parent",
            "create_workspace_invite",
            "delete_subscription",
            "import_brand_fixture_yaml",
            "import_sitemap",
            "list_workspace_invites",
            "remove_workspace_member",
            "resend",
            "revoke_workspace_invite",
            "save_brand",
            "save_campaign",
            "save_integration",
            "save_source",
            "save_subscription",
            "set_enabled_capabilities",
            "set_integration_parent",
            "set_source_enabled",
            "set_workspace_color",
            "set_workspace_member_role",
            "test_integration",
            "verify_workspace_sources",
        ),
        _ADMIN,
    ),
}


class SharedSourceReadOnly(PermissionError):  # noqa: N818 - same style as CapabilityDisabled
    """A workspace tried to edit a shared pack source (F04 AC13)."""


class CapabilityDisabled(PermissionError):  # noqa: N818 - name fixed by ADR-042
    """The workspace has the capability that owns this action switched off (ADR-042)."""


# ADR-042: service -> owning capability, from the manifests. Core services have no entry.
ACTION_CAPABILITY: dict[str, str] = {
    service: slug
    for slug, manifest in capabilities.discover_capabilities().items()
    for service in manifest.services
}


def _authorize(
    conn: psycopg.Connection[Any],
    action: str,
    *,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
) -> WorkspaceRole:
    """Authorize `action`: role via ACTION_ROLES (H1-02), then capability (ADR-042)."""
    role = _execute_require_role(
        conn,
        workspace_id=workspace_id,
        user_id=user_id,
        allowed_roles=ACTION_ROLES[action],
        action=action,
    )
    slug = ACTION_CAPABILITY.get(action)
    if slug and slug not in _execute_get_enabled_capabilities(conn, workspace_id=workspace_id):
        msg = f"Capability '{slug}' is disabled for this workspace"
        raise CapabilityDisabled(msg)
    return role


def _authorized[**P, R](fn: Callable[P, R]) -> Callable[P, R]:
    """Deny-first ACTION_ROLES check keyed by the service name, before any work (H1-02).

    ponytail: opens one extra short connection when the caller passes conn=None;
    fold the check into the service body if that round-trip ever matters.
    """

    # Workspace-less audits (CLI, stateless MCP) persist nothing, so they need no role.
    workspace_optional = inspect.signature(fn).parameters["workspace_id"].default is None

    @functools.wraps(fn)
    def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
        if workspace_optional and kwargs.get("workspace_id") is None:
            return fn(*args, **kwargs)
        conn = cast("psycopg.Connection[Any] | None", args[0] if args else kwargs.get("conn"))
        ids: dict[str, Any] = {
            "workspace_id": kwargs["workspace_id"],
            "user_id": kwargs.get("user_id") or kwargs.get("actor_user_id"),
        }
        if conn is not None:
            _authorize(conn, fn.__name__, **ids)
        else:
            with db.get_connection() as managed_conn:
                _authorize(managed_conn, fn.__name__, **ids)
        return fn(*args, **kwargs)

    return wrapper


def require_role(
    conn: psycopg.Connection[Any] | None = None,
    *,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
    allowed_roles: Sequence[str] = ("admin",),
) -> WorkspaceRole:
    """Verify workspace membership and ensure normalized role is in allowed_roles (ADR-037)."""
    if conn is not None:
        return _execute_require_role(
            conn, workspace_id=workspace_id, user_id=user_id, allowed_roles=allowed_roles
        )
    with db.get_connection() as managed_conn:
        return _execute_require_role(
            managed_conn,
            workspace_id=workspace_id,
            user_id=user_id,
            allowed_roles=allowed_roles,
        )


def get_user_by_email(
    conn: psycopg.Connection[Any] | None = None,
    *,
    email: str,
) -> dict[str, Any] | None:
    """Retrieve user record by email address."""
    if conn is not None:
        return db.get_user_by_email(conn, email=email)
    with db.get_connection() as managed_conn:
        return db.get_user_by_email(managed_conn, email=email)


def get_user_by_id(
    conn: psycopg.Connection[Any] | None = None,
    *,
    user_id: uuid.UUID,
) -> dict[str, Any] | None:
    """Retrieve user record by UUID."""
    if conn is not None:
        return db.get_user_by_id(conn, user_id=user_id)
    with db.get_connection() as managed_conn:
        return db.get_user_by_id(managed_conn, user_id=user_id)


def list_available_industry_packs() -> list[str]:
    """Return available industry pack slugs merged across layered context dirs."""
    return config.list_available_industry_packs()


def get_default_industry_pack() -> str:
    """Return configured default industry pack slug."""
    return config.get_default_industry_pack()


def list_available_brand_fixtures() -> dict[str, Path]:
    """Return discovered brand fixture YAML files merged across layered context dirs."""
    return config.list_available_brand_fixtures()


def check_database_connection() -> str:
    """Verify live database connectivity using existing database role inspection."""
    with db.get_connection() as managed_conn:
        return db.get_current_db_role(managed_conn)


def list_user_workspaces(
    conn: psycopg.Connection[Any] | None = None,
    *,
    user_id: uuid.UUID,
) -> list[dict[str, Any]]:
    """List all workspace memberships for a user."""
    if conn is not None:
        return db.list_user_memberships(conn, user_id=user_id)
    with db.get_connection() as managed_conn:
        return db.list_user_memberships(managed_conn, user_id=user_id)


def _select_primary_campaign(campaigns: list[dict[str, Any]]) -> dict[str, Any] | None:
    return budget.primary_campaign(campaigns)


def _is_non_local_environment() -> bool:
    env_val = os.environ.get("APP_ENV") or os.environ.get("ENV") or "development"
    return env_val.strip().lower() in ("staging", "production", "prod")


def _execute_list_accessible_workspaces(
    conn: psycopg.Connection[Any],
    *,
    user_id: uuid.UUID,
) -> list[dict[str, Any]]:
    memberships = db.list_user_memberships(conn, user_id=user_id)
    result: list[dict[str, Any]] = []
    for member in memberships:
        ws_id = uuid.UUID(str(member["workspace_id"]))
        campaigns = db.list_campaigns(conn, workspace_id=ws_id)
        primary = _select_primary_campaign(campaigns)
        result.append(
            {
                "workspace_id": ws_id,
                "slug": member["slug"],
                "name": member["name"],
                "industry_pack": member["industry_pack"],
                "timezone": member["timezone"],
                "color": member.get("color"),
                "role": member["role"],
                "campaign_count": len(campaigns),
                "campaign_id": primary["id"] if primary is not None else None,
                "campaign_name": primary["name"] if primary is not None else None,
                "locale": primary["locale"] if primary is not None else None,
                "market": primary["market"] if primary is not None else None,
                "monthly_cap_usd": (
                    Decimal(str(primary["monthly_cap_usd"])).quantize(Decimal("0.01"))
                    if primary is not None
                    else None
                ),
                "run_cap_usd": (
                    Decimal(str(primary["run_cap_usd"])).quantize(Decimal("0.01"))
                    if primary is not None
                    else None
                ),
            }
        )
    return result


def list_accessible_workspaces(
    conn: psycopg.Connection[Any] | None = None,
    *,
    user_id: uuid.UUID,
) -> list[dict[str, Any]]:
    """List workspaces where user_id holds membership, enriched with campaign caps."""
    if conn is not None:
        return _execute_list_accessible_workspaces(conn, user_id=user_id)
    with db.get_connection() as managed_conn:
        return _execute_list_accessible_workspaces(managed_conn, user_id=user_id)


def _execute_get_workspace_owner_identity(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
) -> dict[str, Any] | None:
    if _is_non_local_environment():
        msg = "Workspace owner fallback is forbidden in staging or production environments"
        raise PermissionError(msg)
    owner = db.get_workspace_owner(conn, workspace_id=workspace_id)
    if owner is None:
        return None
    owner_user = db.get_user_by_id(conn, user_id=uuid.UUID(str(owner["user_id"])))
    if owner_user is None:  # pragma: no cover - defensive FK invariant
        return None
    return {
        "workspace_id": workspace_id,
        "user_id": owner_user["user_id"],
        "email": owner_user["email"],
        "name": owner_user.get("name"),
        "role": owner["role"],
    }


def get_workspace_owner_identity(
    conn: psycopg.Connection[Any] | None = None,
    *,
    workspace_id: uuid.UUID,
) -> dict[str, Any] | None:
    """Resolve owner user_id/email for a workspace in non-production environments (ADR-027)."""
    if conn is not None:
        return _execute_get_workspace_owner_identity(conn, workspace_id=workspace_id)
    with db.get_connection() as managed_conn:
        return _execute_get_workspace_owner_identity(managed_conn, workspace_id=workspace_id)


# runs.code_version marks ad-hoc runs (import, ingest), stored ones too: do not change it.
_ADHOC_RUN_VERSION = "m5-07"


def _newest_run(runs: Sequence[dict[str, Any]]) -> dict[str, Any] | None:
    """First run that is not ad hoc, else the first; `runs` is newest first (#297)."""
    regular = (r for r in runs if r["code_version"] != _ADHOC_RUN_VERSION)
    return next(regular, runs[0] if runs else None)


def run_to_score(runs: Sequence[dict[str, Any]]) -> dict[str, Any] | None:
    """Run that scoring without a run ID uses; `runs` is newest first.

    Scoring is a paid action, so it never restarts a stopped run that nobody named (#297).
    """
    active = (r for r in runs if r["status"] in ("queued", "running"))
    run = next(active, runs[0] if runs else None)
    if run is not None and run["status"] in ("failed", "blocked"):
        msg = f"Run {run['id']} is {run['status']}: re-run it before you score"
        raise ValueError(msg)
    return run


def _summarize_latest_run(run_row: dict[str, Any] | None) -> dict[str, Any] | None:
    if run_row is None:
        return None
    return {
        "id": run_row["id"],
        "campaign_id": run_row["campaign_id"],
        "status": run_row["status"],
        "stage": run_row.get("stage"),
        "cost_usd": run_row.get("cost_usd"),
        "created_at": run_row["created_at"],
        "finished_at": run_row.get("finished_at"),
    }


def _execute_get_workspace_status(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
    latest_drafts_only: bool = False,
) -> dict[str, Any]:
    ws = _execute_get_workspace_for_member(conn, workspace_id=workspace_id, user_id=user_id)
    campaigns = db.list_campaigns(conn, workspace_id=workspace_id)
    primary = _select_primary_campaign(campaigns)
    monthly_spend = db.get_monthly_spend(conn, workspace_id=workspace_id).quantize(
        Decimal("0.000001")
    )
    monthly_cap = (
        Decimal(str(primary["monthly_cap_usd"])).quantize(Decimal("0.01"))
        if primary is not None
        else None
    )
    monthly_remaining = (
        max(Decimal("0.000000"), monthly_cap - monthly_spend) if monthly_cap is not None else None
    )
    sources = db.list_sources(
        conn,
        workspace_id=workspace_id,
        industry_pack=str(ws["industry_pack"]),
        include_shared=True,
    )
    configured_ports = db.list_effective_integration_ports(conn, workspace_id=workspace_id)
    awaiting_topics = db.list_opportunities(conn, workspace_id=workspace_id, status="scored")
    drafts_awaiting = (
        db.count_ideas_awaiting_review(conn, workspace_id=workspace_id)
        if latest_drafts_only
        else len(db.list_drafts_for_review(conn, workspace_id=workspace_id, statuses=("pass",)))
    )
    runs = db.list_runs(conn, workspace_id=workspace_id)
    return {
        "workspace_id": uuid.UUID(str(ws["workspace_id"])),
        "slug": ws["slug"],
        "name": ws["name"],
        "industry_pack": ws["industry_pack"],
        "timezone": ws["timezone"],
        "locale": primary["locale"] if primary is not None else None,
        "market": primary["market"] if primary is not None else None,
        "monthly_spend_usd": monthly_spend,
        "monthly_cap_usd": monthly_cap,
        "monthly_remaining_usd": monthly_remaining,
        "run_cap_usd": (
            Decimal(str(primary["run_cap_usd"])).quantize(Decimal("0.01"))
            if primary is not None
            else None
        ),
        "active_sources_count": sum(1 for s in sources if s.get("enabled")),
        "total_sources_count": len(sources),
        "configured_integrations_count": len(configured_ports),
        "configured_ports": configured_ports,
        "gate1_awaiting_count": len(awaiting_topics),
        "gate2_awaiting_count": drafts_awaiting,
        "latest_run": _summarize_latest_run(_newest_run(runs)),
    }


def get_workspace_status(
    conn: psycopg.Connection[Any] | None = None,
    *,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
    latest_drafts_only: bool = False,
) -> dict[str, Any]:
    """Summarize workspace spend, pending approvals, sources, integrations, and latest run."""
    if conn is not None:
        return _execute_get_workspace_status(
            conn, workspace_id=workspace_id, user_id=user_id, latest_drafts_only=latest_drafts_only
        )
    with db.get_connection() as managed_conn:
        return _execute_get_workspace_status(
            managed_conn,
            workspace_id=workspace_id,
            user_id=user_id,
            latest_drafts_only=latest_drafts_only,
        )


WORKSPACE_SLUG_RE = re.compile(r"^[a-z0-9-]{3,40}$")


def create_workspace(
    conn: psycopg.Connection[Any] | None = None,
    *,
    slug: str,
    name: str,
    industry_pack: str | None = None,
    timezone: str = "America/Sao_Paulo",
) -> dict[str, Any]:
    """Validate inputs and provision a workspace row (F01, M5-01)."""
    resolved_pack = industry_pack or config.get_default_industry_pack()
    if conn is not None:
        return _execute_create_workspace(
            conn,
            slug=slug,
            name=name,
            industry_pack=resolved_pack,
            timezone=timezone,
        )
    with db.get_connection() as managed_conn:
        return _execute_create_workspace(
            managed_conn,
            slug=slug,
            name=name,
            industry_pack=resolved_pack,
            timezone=timezone,
        )


def _execute_create_workspace(
    conn: psycopg.Connection[Any],
    *,
    slug: str,
    name: str,
    industry_pack: str,
    timezone: str,
) -> dict[str, Any]:
    clean_slug = slug.strip()
    if not WORKSPACE_SLUG_RE.match(clean_slug):
        msg = f"Invalid workspace slug '{slug}': must be 3-40 lowercase letters, digits, or hyphens"
        raise ValueError(msg)

    clean_name = name.strip()
    if not clean_name:
        msg = "Workspace name must not be empty"
        raise ValueError(msg)

    clean_pack = industry_pack.strip()
    try:
        loaded_pack = config.load_industry_pack(clean_pack)
    except config.PackValidationError as exc:
        raise ValueError(str(exc)) from exc

    clean_tz = timezone.strip()
    try:
        ZoneInfo(clean_tz)
    except (ZoneInfoNotFoundError, KeyError, ValueError) as exc:
        msg = f"Invalid IANA timezone '{timezone}'"
        raise ValueError(msg) from exc

    try:
        ws_id = db.create_workspace(
            conn,
            slug=clean_slug,
            name=clean_name,
            industry_pack=clean_pack,
            timezone=clean_tz,
        )
    except psycopg.errors.UniqueViolation as exc:
        msg = f"Workspace with slug '{clean_slug}' already exists"
        raise ValueError(msg) from exc

    db.set_workspace_config_key(
        conn,
        workspace_id=ws_id,
        key="industry_pack_snapshot",
        value=loaded_pack.model_dump(mode="json"),
    )

    return {
        "workspace_id": ws_id,
        "slug": clean_slug,
        "name": clean_name,
        "industry_pack": clean_pack,
        "timezone": clean_tz,
    }


def add_workspace_owner(
    conn: psycopg.Connection[Any] | None = None,
    *,
    workspace_slug: str,
    email: str,
    actor_user_id: uuid.UUID | None = None,
) -> dict[str, Any]:
    """Provision an owner membership in a workspace and emit audit event (F01 AC5)."""
    if conn is not None:
        return _execute_add_workspace_owner(
            conn,
            workspace_slug=workspace_slug,
            email=email,
            actor_user_id=actor_user_id,
        )
    with db.get_connection() as managed_conn:
        return _execute_add_workspace_owner(
            managed_conn,
            workspace_slug=workspace_slug,
            email=email,
            actor_user_id=actor_user_id,
        )


def _execute_add_workspace_owner(
    conn: psycopg.Connection[Any],
    *,
    workspace_slug: str,
    email: str,
    actor_user_id: uuid.UUID | None = None,
) -> dict[str, Any]:
    workspace = db.get_workspace_by_slug(conn, slug=workspace_slug)
    if workspace is None:
        raise ValueError(f"Workspace with slug '{workspace_slug}' does not exist")

    clean_email = email.strip().lower()
    user = db.create_or_get_user(conn, email=clean_email)
    membership = db.create_membership(
        conn,
        workspace_id=workspace["workspace_id"],
        user_id=user["user_id"],
        role="owner",
    )

    events.emit(
        conn,
        workspace_id=workspace["workspace_id"],
        event_type="membership.created",
        entity_type="membership",
        entity_id=user["user_id"],
        payload={
            "user_id": str(user["user_id"]),
            "email": clean_email,
            "role": "owner",
        },
        actor_user_id=actor_user_id or user["user_id"],
    )

    return {
        "workspace": workspace,
        "user": user,
        "membership": membership,
    }


def _execute_set_workspace_member_role(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    actor_user_id: uuid.UUID,
    target_user_id: uuid.UUID,
    role: str,
) -> dict[str, Any]:
    target_role = normalize_workspace_role(role)
    _execute_require_role(
        conn,
        workspace_id=workspace_id,
        user_id=actor_user_id,
        allowed_roles=("admin",),
        action="managing workspace roles",
    )
    target_user = db.get_user_by_id(conn, user_id=target_user_id)
    if target_user is None:
        msg = f"User {target_user_id} not found"
        raise ValueError(msg)

    with conn.transaction():
        existing = db.get_membership(conn, workspace_id=workspace_id, user_id=target_user_id)
        if (
            existing is not None
            and normalize_workspace_role(str(existing["role"])) == "admin"
            and target_role != "admin"
            and db.count_workspace_admins(conn, workspace_id=workspace_id) <= 1
        ):
            msg = f"Cannot demote the last admin of workspace {workspace_id}"
            raise ValueError(msg)

        saved = db.create_membership(
            conn,
            workspace_id=workspace_id,
            user_id=target_user_id,
            role=target_role,
        )
        events.emit(
            conn,
            workspace_id=workspace_id,
            event_type="membership.role_updated",
            entity_type="membership",
            entity_id=target_user_id,
            payload={
                "user_id": str(target_user_id),
                "previous_role": existing["role"] if existing is not None else None,
                "role": target_role,
            },
            actor_user_id=actor_user_id,
        )
    return saved


@_authorized
def set_workspace_member_role(
    conn: psycopg.Connection[Any] | None = None,
    *,
    workspace_id: uuid.UUID,
    actor_user_id: uuid.UUID,
    target_user_id: uuid.UUID,
    role: str,
) -> dict[str, Any]:
    """Assign or update a workspace member's RBAC role with last-admin protection (ADR-037)."""
    if conn is not None:
        return _execute_set_workspace_member_role(
            conn,
            workspace_id=workspace_id,
            actor_user_id=actor_user_id,
            target_user_id=target_user_id,
            role=role,
        )
    with db.get_connection() as managed_conn:
        return _execute_set_workspace_member_role(
            managed_conn,
            workspace_id=workspace_id,
            actor_user_id=actor_user_id,
            target_user_id=target_user_id,
            role=role,
        )


def _execute_list_workspace_members(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
) -> list[dict[str, Any]]:
    require_member(conn, workspace_id=workspace_id, user_id=user_id)
    rows = db.list_workspace_members(conn, workspace_id=workspace_id)
    return [{**row, "normalized_role": normalize_workspace_role(str(row["role"]))} for row in rows]


def list_workspace_members(
    conn: psycopg.Connection[Any] | None = None,
    *,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
) -> list[dict[str, Any]]:
    """List workspace members enriched with normalized RBAC role (ADR-037)."""
    if conn is not None:
        return _execute_list_workspace_members(conn, workspace_id=workspace_id, user_id=user_id)
    with db.get_connection() as managed_conn:
        return _execute_list_workspace_members(
            managed_conn, workspace_id=workspace_id, user_id=user_id
        )


def _execute_remove_workspace_member(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    actor_user_id: uuid.UUID,
    target_user_id: uuid.UUID,
) -> bool:
    _execute_require_role(
        conn,
        workspace_id=workspace_id,
        user_id=actor_user_id,
        allowed_roles=("admin",),
        action="removing workspace members",
    )
    with conn.transaction():
        existing = db.get_membership(conn, workspace_id=workspace_id, user_id=target_user_id)
        if existing is None:
            return False
        if (
            normalize_workspace_role(str(existing["role"])) == "admin"
            and db.count_workspace_admins(conn, workspace_id=workspace_id) <= 1
        ):
            msg = f"Cannot remove the last admin of workspace {workspace_id}"
            raise ValueError(msg)

        deleted = db.delete_workspace_member(
            conn, workspace_id=workspace_id, user_id=target_user_id
        )
        events.emit(
            conn,
            workspace_id=workspace_id,
            event_type="membership.removed",
            entity_type="membership",
            entity_id=target_user_id,
            payload={"user_id": str(target_user_id), "previous_role": existing["role"]},
            actor_user_id=actor_user_id,
        )
    return deleted


def remove_workspace_member(
    conn: psycopg.Connection[Any] | None = None,
    *,
    workspace_id: uuid.UUID,
    actor_user_id: uuid.UUID,
    target_user_id: uuid.UUID,
) -> bool:
    """Remove a member from a workspace while protecting the last admin (ADR-037)."""
    if conn is not None:
        return _execute_remove_workspace_member(
            conn,
            workspace_id=workspace_id,
            actor_user_id=actor_user_id,
            target_user_id=target_user_id,
        )
    with db.get_connection() as managed_conn:
        return _execute_remove_workspace_member(
            managed_conn,
            workspace_id=workspace_id,
            actor_user_id=actor_user_id,
            target_user_id=target_user_id,
        )


def _hash_invite_token(raw_token: str) -> str:
    cleaned = raw_token.strip()
    if not cleaned:
        msg = "Invalid or unknown invite token"
        raise ValueError(msg)
    return hashlib.sha256(cleaned.encode("utf-8")).hexdigest()


def _validate_pending_invite_row(invite: dict[str, Any] | None) -> dict[str, Any]:
    if invite is None:
        msg = "Invalid or unknown invite token"
        raise ValueError(msg)
    if invite.get("accepted_at") is not None:
        msg = "This invitation has already been accepted"
        raise ValueError(msg)
    if invite.get("revoked_at") is not None:
        msg = "This invitation has been revoked"
        raise ValueError(msg)
    expires_at = invite["expires_at"]
    if expires_at <= datetime.now(UTC):
        msg = "This invitation has expired"
        raise ValueError(msg)
    return invite


def _execute_create_workspace_invite(
    conn: psycopg.Connection[Any],
    params: dict[str, Any],
) -> dict[str, Any]:
    workspace_id: uuid.UUID = params["workspace_id"]
    actor_user_id: uuid.UUID = params["actor_user_id"]
    clean_email = str(params["email"]).strip().lower()
    target_role = normalize_workspace_role(str(params["role"]))
    expires_in_days = int(params["expires_in_days"])

    _execute_require_role(
        conn,
        workspace_id=workspace_id,
        user_id=actor_user_id,
        allowed_roles=("admin",),
        action="creating workspace invites",
    )
    if "@" not in clean_email or clean_email.startswith("@") or clean_email.endswith("@"):
        msg = f"Invalid email: '{clean_email}'. Provide a valid email address."
        raise ValueError(msg)
    if expires_in_days < 1 or expires_in_days > 30:
        msg = "expires_in_days must be between 1 and 30"
        raise ValueError(msg)

    raw_token = f"macy_inv_{secrets.token_urlsafe(32)}"
    token_hash = _hash_invite_token(raw_token)
    expires_at = datetime.now(UTC) + timedelta(days=expires_in_days)

    with conn.transaction():
        saved = db.create_workspace_invite(
            conn,
            workspace_id=workspace_id,
            email=clean_email,
            role=target_role,
            token_hash=token_hash,
            invited_by=actor_user_id,
            expires_at=expires_at,
        )
        events.emit(
            conn,
            workspace_id=workspace_id,
            event_type="workspace.invite_created",
            entity_type="workspace_invite",
            entity_id=uuid.UUID(str(saved["id"])),
            payload={
                "invite_id": str(saved["id"]),
                "email": clean_email,
                "role": target_role,
                "expires_at": expires_at.isoformat(),
            },
            actor_user_id=actor_user_id,
        )
    return {**saved, "token": raw_token}


@_authorized
def create_workspace_invite(  # noqa: PLR0913
    conn: psycopg.Connection[Any] | None = None,
    *,
    workspace_id: uuid.UUID,
    actor_user_id: uuid.UUID,
    email: str,
    role: str = "editor",
    expires_in_days: int = 7,
) -> dict[str, Any]:
    """Create a 7-day single-use Magic Invite Link returning the raw token once (ADR-037)."""
    payload = {
        "workspace_id": workspace_id,
        "actor_user_id": actor_user_id,
        "email": email,
        "role": role,
        "expires_in_days": expires_in_days,
    }
    if conn is not None:
        return _execute_create_workspace_invite(conn, payload)
    with db.get_connection() as managed_conn:
        return _execute_create_workspace_invite(managed_conn, payload)


def _execute_list_workspace_invites(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
) -> list[dict[str, Any]]:
    _execute_require_role(
        conn,
        workspace_id=workspace_id,
        user_id=user_id,
        allowed_roles=("admin",),
        action="listing workspace invites",
    )
    return db.list_workspace_invites(conn, workspace_id=workspace_id)


def list_workspace_invites(
    conn: psycopg.Connection[Any] | None = None,
    *,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
) -> list[dict[str, Any]]:
    """List workspace invitations (without raw tokens or hashes) for admins (ADR-037)."""
    if conn is not None:
        return _execute_list_workspace_invites(conn, workspace_id=workspace_id, user_id=user_id)
    with db.get_connection() as managed_conn:
        return _execute_list_workspace_invites(
            managed_conn, workspace_id=workspace_id, user_id=user_id
        )


def _execute_revoke_workspace_invite(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    actor_user_id: uuid.UUID,
    invite_id: uuid.UUID,
) -> dict[str, Any]:
    _execute_require_role(
        conn,
        workspace_id=workspace_id,
        user_id=actor_user_id,
        allowed_roles=("admin",),
        action="revoking workspace invites",
    )
    with conn.transaction():
        revoked = db.revoke_workspace_invite(
            conn,
            workspace_id=workspace_id,
            invite_id=invite_id,
            revoked_at=datetime.now(UTC),
        )
        if revoked is None:
            msg = f"Invitation {invite_id} not found or no longer pending"
            raise ValueError(msg)
        events.emit(
            conn,
            workspace_id=workspace_id,
            event_type="workspace.invite_revoked",
            entity_type="workspace_invite",
            entity_id=invite_id,
            payload={"invite_id": str(invite_id), "email": revoked["email"]},
            actor_user_id=actor_user_id,
        )
    return revoked


def revoke_workspace_invite(
    conn: psycopg.Connection[Any] | None = None,
    *,
    workspace_id: uuid.UUID,
    actor_user_id: uuid.UUID,
    invite_id: uuid.UUID,
) -> dict[str, Any]:
    """Revoke a pending workspace invitation immediately (ADR-037)."""
    if conn is not None:
        return _execute_revoke_workspace_invite(
            conn,
            workspace_id=workspace_id,
            actor_user_id=actor_user_id,
            invite_id=invite_id,
        )
    with db.get_connection() as managed_conn:
        return _execute_revoke_workspace_invite(
            managed_conn,
            workspace_id=workspace_id,
            actor_user_id=actor_user_id,
            invite_id=invite_id,
        )


def _execute_inspect_workspace_invite(
    conn: psycopg.Connection[Any],
    *,
    token: str,
) -> dict[str, Any]:
    token_hash = _hash_invite_token(token)
    row = _validate_pending_invite_row(
        db.get_workspace_invite_by_token_hash(conn, token_hash=token_hash)
    )
    return {
        "invite_id": row["id"],
        "workspace_id": row["workspace_id"],
        "workspace_slug": row["workspace_slug"],
        "workspace_name": row["workspace_name"],
        "email": row["email"],
        "role": row["role"],
        "expires_at": row["expires_at"],
    }


def inspect_workspace_invite(
    conn: psycopg.Connection[Any] | None = None,
    *,
    token: str,
) -> dict[str, Any]:
    """Validate a pending Magic Invite token and return public workspace summary (ADR-037)."""
    if conn is not None:
        return _execute_inspect_workspace_invite(conn, token=token)
    with db.get_connection() as managed_conn:
        return _execute_inspect_workspace_invite(managed_conn, token=token)


def _execute_accept_workspace_invite(
    conn: psycopg.Connection[Any],
    params: dict[str, Any],
) -> dict[str, Any]:
    token_hash = _hash_invite_token(str(params["token"]))
    clean_email = str(params["email"]).strip().lower()
    password: str | None = params.get("password")
    name: str | None = params.get("name")

    with conn.transaction():
        invite = _validate_pending_invite_row(
            db.get_workspace_invite_by_token_hash(conn, token_hash=token_hash, for_update=True)
        )
        if clean_email != str(invite["email"]).strip().lower():
            msg = "Authenticated email does not match invited email address"
            raise PermissionError(msg)

        ws_id = uuid.UUID(str(invite["workspace_id"]))
        invite_id = uuid.UUID(str(invite["id"]))
        account_exists = db.get_user_auth_by_email(conn, email=clean_email) is not None
        authenticated = _prove_invitee_identity(
            conn,
            clean_email=clean_email,
            account_exists=account_exists,
            password=password,
            authenticated_email=params.get("authenticated_email"),
        )
        user = db.create_or_get_user(conn, email=clean_email, name=name)
        user_id = uuid.UUID(str(user["user_id"]))
        if not account_exists and password is not None:
            set_local_password(conn, user_id=user_id, password=password)

        existing = db.get_membership(conn, workspace_id=ws_id, user_id=user_id)
        effective_role = str(invite["role"])
        if existing is not None:
            effective_role = max(
                effective_role,
                normalize_workspace_role(str(existing["role"])),
                key=_ROLE_RANK.__getitem__,
            )

        membership = db.create_membership(
            conn, workspace_id=ws_id, user_id=user_id, role=effective_role
        )
        accepted = db.mark_workspace_invite_accepted(
            conn, workspace_id=ws_id, invite_id=invite_id, accepted_at=datetime.now(UTC)
        )
        assert accepted is not None  # noqa: S101
        events.emit(
            conn,
            workspace_id=ws_id,
            event_type="workspace.invite_accepted",
            entity_type="workspace_invite",
            entity_id=invite_id,
            payload={
                "invite_id": str(invite_id),
                "user_id": str(user_id),
                "email": clean_email,
                "role": effective_role,
            },
            actor_user_id=user_id,
        )
    return {
        "workspace_id": ws_id,
        "user": user,
        "membership": membership,
        "invite": accepted,
        "authenticated": authenticated,
    }


_ROLE_RANK: dict[str, int] = {"viewer": 0, "editor": 1, "admin": 2}


def _prove_invitee_identity(
    conn: psycopg.Connection[Any],
    *,
    clean_email: str,
    account_exists: bool,
    password: str | None,
    authenticated_email: str | None,
) -> bool:
    """Return whether the caller authenticated as the invitee (H1-01, ADR-037).

    An invite token grants membership, never account control: an existing account
    must prove identity and keeps its credentials; a new account may set a password.
    """
    if str(authenticated_email or "").strip().lower() == clean_email:
        return True
    if not account_exists:
        return password is not None
    if password is not None:
        with contextlib.suppress(passwords.AuthError):
            authenticate_local_user(conn, email=clean_email, password=password)
            return True
    msg = f"An account already exists for {clean_email}. Sign in as {clean_email} to accept."
    raise PermissionError(msg)


def accept_workspace_invite(  # noqa: PLR0913
    conn: psycopg.Connection[Any] | None = None,
    *,
    token: str,
    email: str,
    password: str | None = None,
    name: str | None = None,
    authenticated_email: str | None = None,
) -> dict[str, Any]:
    """Redeem a single-use Magic Invite Link atomically into workspace membership (ADR-037).

    `authenticated_email` is the caller's already-verified sign-in identity, if any.
    """
    payload = {
        "token": token,
        "email": email,
        "password": password,
        "name": name,
        "authenticated_email": authenticated_email,
    }
    if conn is not None:
        return _execute_accept_workspace_invite(conn, payload)
    with db.get_connection() as managed_conn:
        return _execute_accept_workspace_invite(managed_conn, payload)


def _execute_create_user_mcp_token(
    conn: psycopg.Connection[Any],
    params: dict[str, Any],
) -> dict[str, Any]:
    workspace_id: uuid.UUID = params["workspace_id"]
    user_id: uuid.UUID = params["user_id"]
    actor_user_id: uuid.UUID = params["actor_user_id"] or user_id
    clean_name = str(params["name"]).strip()
    expires_in_days: int | None = params["expires_in_days"]

    if not clean_name:
        msg = "Token name must not be empty"
        raise ValueError(msg)
    if actor_user_id != user_id:
        _execute_require_role(
            conn,
            workspace_id=workspace_id,
            user_id=actor_user_id,
            allowed_roles=("admin",),
            action="creating MCP tokens for another user",
        )
    _execute_require_role(
        conn,
        workspace_id=workspace_id,
        user_id=user_id,
        allowed_roles=("admin", "editor", "viewer"),
        action="creating MCP tokens",
    )
    if expires_in_days is not None and (expires_in_days < 1 or expires_in_days > 365):
        msg = "expires_in_days must be between 1 and 365"
        raise ValueError(msg)

    raw_token = f"macy_pat_{secrets.token_urlsafe(32)}"
    token_prefix = raw_token[:14]
    token_hash = _hash_invite_token(raw_token)
    expires_at = (
        datetime.now(UTC) + timedelta(days=expires_in_days) if expires_in_days is not None else None
    )

    with conn.transaction():
        saved = db.create_user_mcp_token(
            conn,
            workspace_id=workspace_id,
            user_id=user_id,
            name=clean_name,
            token_prefix=token_prefix,
            token_hash=token_hash,
            expires_at=expires_at,
        )
        events.emit(
            conn,
            workspace_id=workspace_id,
            event_type="mcp_token.created",
            entity_type="user_mcp_token",
            entity_id=uuid.UUID(str(saved["id"])),
            payload={
                "token_id": str(saved["id"]),
                "user_id": str(user_id),
                "name": clean_name,
                "token_prefix": token_prefix,
            },
            actor_user_id=actor_user_id,
        )
    return {**saved, "token": raw_token}


@_authorized
def create_user_mcp_token(  # noqa: PLR0913
    conn: psycopg.Connection[Any] | None = None,
    *,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
    name: str,
    actor_user_id: uuid.UUID | None = None,
    expires_in_days: int | None = None,
) -> dict[str, Any]:
    """Issue a per-user macy_pat_... token returning the raw secret once (ADR-038)."""
    payload = {
        "workspace_id": workspace_id,
        "user_id": user_id,
        "name": name,
        "actor_user_id": actor_user_id,
        "expires_in_days": expires_in_days,
    }
    if conn is not None:
        return _execute_create_user_mcp_token(conn, payload)
    with db.get_connection() as managed_conn:
        return _execute_create_user_mcp_token(managed_conn, payload)


def _execute_list_user_mcp_tokens(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
) -> list[dict[str, Any]]:
    _execute_require_role(
        conn,
        workspace_id=workspace_id,
        user_id=user_id,
        allowed_roles=("admin", "editor", "viewer"),
        action="listing MCP tokens",
    )
    return db.list_user_mcp_tokens(conn, workspace_id=workspace_id, user_id=user_id)


def list_user_mcp_tokens(
    conn: psycopg.Connection[Any] | None = None,
    *,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
) -> list[dict[str, Any]]:
    """List a member's MCP tokens in a workspace without exposing hashes (ADR-038)."""
    if conn is not None:
        return _execute_list_user_mcp_tokens(conn, workspace_id=workspace_id, user_id=user_id)
    with db.get_connection() as managed_conn:
        return _execute_list_user_mcp_tokens(
            managed_conn, workspace_id=workspace_id, user_id=user_id
        )


def _execute_revoke_user_mcp_token(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    token_id: uuid.UUID,
    actor_user_id: uuid.UUID,
) -> dict[str, Any]:
    role = _execute_require_role(
        conn,
        workspace_id=workspace_id,
        user_id=actor_user_id,
        allowed_roles=("admin", "editor", "viewer"),
        action="revoking MCP tokens",
    )
    target_user_id = None if role == "admin" else actor_user_id
    with conn.transaction():
        revoked = db.revoke_user_mcp_token(
            conn,
            workspace_id=workspace_id,
            token_id=token_id,
            user_id=target_user_id,
            revoked_at=datetime.now(UTC),
        )
        if revoked is None:
            msg = f"MCP token {token_id} not found or already revoked"
            raise ValueError(msg)
        events.emit(
            conn,
            workspace_id=workspace_id,
            event_type="mcp_token.revoked",
            entity_type="user_mcp_token",
            entity_id=token_id,
            payload={"token_id": str(token_id), "user_id": str(revoked["user_id"])},
            actor_user_id=actor_user_id,
        )
    return revoked


def revoke_user_mcp_token(
    conn: psycopg.Connection[Any] | None = None,
    *,
    workspace_id: uuid.UUID,
    token_id: uuid.UUID,
    actor_user_id: uuid.UUID,
) -> dict[str, Any]:
    """Revoke a per-user MCP token immediately (ADR-038)."""
    if conn is not None:
        return _execute_revoke_user_mcp_token(
            conn, workspace_id=workspace_id, token_id=token_id, actor_user_id=actor_user_id
        )
    with db.get_connection() as managed_conn:
        return _execute_revoke_user_mcp_token(
            managed_conn,
            workspace_id=workspace_id,
            token_id=token_id,
            actor_user_id=actor_user_id,
        )


def _execute_verify_user_mcp_token(
    conn: psycopg.Connection[Any],
    *,
    raw_token: str,
) -> dict[str, Any] | None:
    clean = raw_token.strip()
    if not clean.startswith("macy_pat_"):
        return None
    now = datetime.now(UTC)
    row = db.get_active_user_mcp_token_by_hash(conn, token_hash=_hash_invite_token(clean), now=now)
    if row is None:
        return None
    ws_config = row.get("workspace_config")
    raw_caps = ws_config.get("enabled_capabilities") if isinstance(ws_config, dict) else None
    enabled = capabilities.normalize_enabled_capabilities(
        raw_caps if isinstance(raw_caps, list) else None
    )
    if "remote-mcp" not in enabled:
        return None
    ws_id = uuid.UUID(str(row["workspace_id"]))
    db.touch_user_mcp_token_last_used(
        conn, workspace_id=ws_id, token_id=uuid.UUID(str(row["token_id"])), last_used_at=now
    )
    return {
        "token_id": uuid.UUID(str(row["token_id"])),
        "workspace_id": uuid.UUID(str(row["workspace_id"])),
        "user_id": uuid.UUID(str(row["user_id"])),
        "email": str(row["email"]).strip().lower(),
        "role": normalize_workspace_role(str(row["role"])),
    }


def verify_user_mcp_token(
    conn: psycopg.Connection[Any] | None = None,
    *,
    raw_token: str,
) -> dict[str, Any] | None:
    """Verify a macy_pat_... token and return workspace/member identity if active (ADR-038)."""
    if conn is not None:
        return _execute_verify_user_mcp_token(conn, raw_token=raw_token)
    with db.get_connection() as managed_conn:
        res = _execute_verify_user_mcp_token(managed_conn, raw_token=raw_token)
        if res is not None:
            managed_conn.commit()
        return res


def _is_remote_mcp_enabled(ws_config: Any) -> bool:
    raw_caps = ws_config.get("enabled_capabilities") if isinstance(ws_config, dict) else None
    enabled = capabilities.normalize_enabled_capabilities(
        raw_caps if isinstance(raw_caps, list) else None
    )
    return "remote-mcp" in enabled


def register_oauth_client(  # noqa: PLR0913
    conn: psycopg.Connection[Any] | None = None,
    *,
    client_id: str,
    client_secret: str | None,
    client_name: str,
    redirect_uris: list[str],
    grant_types: list[str],
    response_types: list[str],
    token_endpoint_auth_method: str,
    scope: str | None,
    metadata: dict[str, Any],
) -> dict[str, Any]:
    """Persist an RFC 7591 dynamically registered OAuth 2.1 client (ADR-038)."""
    secret_hash = _hash_invite_token(client_secret) if client_secret else None

    def _run(c: psycopg.Connection[Any]) -> dict[str, Any]:
        with c.transaction():
            return db.create_oauth_client(
                c,
                client_id=client_id,
                client_secret_hash=secret_hash,
                client_name=client_name,
                redirect_uris=redirect_uris,
                grant_types=grant_types,
                response_types=response_types,
                token_endpoint_auth_method=token_endpoint_auth_method,
                scope=scope,
                metadata=metadata,
            )

    if conn is not None:
        return _run(conn)
    with db.get_connection() as managed_conn:
        return _run(managed_conn)


def get_oauth_client(
    conn: psycopg.Connection[Any] | None = None,
    *,
    client_id: str,
) -> dict[str, Any] | None:
    """Look up a registered OAuth 2.1 client by client_id."""
    if conn is not None:
        return db.get_oauth_client(conn, client_id=client_id)
    with db.get_connection() as managed_conn:
        return db.get_oauth_client(managed_conn, client_id=client_id)


def create_oauth_pending_request(  # noqa: PLR0913
    conn: psycopg.Connection[Any] | None = None,
    *,
    client_id: str,
    redirect_uri: str,
    code_challenge: str,
    state: str | None,
    scopes: list[str],
    resource: str | None = None,
) -> str:
    """Create a 10-minute pending OAuth authorization request for /oauth/consent."""
    pending_id = f"req_{secrets.token_urlsafe(24)}"
    expires_at = datetime.now(UTC) + timedelta(minutes=10)

    def _run(c: psycopg.Connection[Any]) -> str:
        with c.transaction():
            db.create_pending_oauth_grant(
                c,
                pending_request_id=pending_id,
                client_id=client_id,
                redirect_uri=redirect_uri,
                code_challenge=code_challenge,
                state=state,
                scopes=scopes,
                resource=resource,
                expires_at=expires_at,
            )
        return pending_id

    if conn is not None:
        return _run(conn)
    with db.get_connection() as managed_conn:
        return _run(managed_conn)


def get_oauth_consent_request(
    conn: psycopg.Connection[Any] | None = None,
    *,
    pending_request_id: str,
) -> dict[str, Any] | None:
    """Return the client name and redirect URI a consent page must show (H1-05)."""
    now = datetime.now(UTC)
    if conn is not None:
        return db.get_pending_oauth_request(conn, pending_request_id=pending_request_id, now=now)
    with db.get_connection() as managed_conn:
        return db.get_pending_oauth_request(
            managed_conn, pending_request_id=pending_request_id, now=now
        )


def approve_oauth_consent(
    conn: psycopg.Connection[Any] | None = None,
    *,
    pending_request_id: str,
    user_id: uuid.UUID,
    workspace_slug: str,
) -> dict[str, Any]:
    """Check remote-mcp and membership of the signed-in user, and mint a single-use code.

    The caller (Studio consent page) has already verified the Studio session (ADR-040).
    """

    def _run(c: psycopg.Connection[Any]) -> dict[str, Any]:
        ws = db.get_workspace_by_slug(c, slug=workspace_slug.strip().lower())
        if ws is None:
            msg = f"Workspace '{workspace_slug}' not found"
            raise ValueError(msg)
        ws_id = uuid.UUID(str(ws["workspace_id"]))
        require_member(c, workspace_id=ws_id, user_id=user_id)
        if "remote-mcp" not in _execute_get_enabled_capabilities(c, workspace_id=ws_id):
            msg = f"Capability 'remote-mcp' is disabled for workspace '{workspace_slug}'"
            raise PermissionError(msg)

        raw_code = f"macy_code_{secrets.token_urlsafe(32)}"
        now = datetime.now(UTC)
        with c.transaction():
            approved = db.approve_pending_oauth_grant(
                c,
                pending_request_id=pending_request_id,
                workspace_id=ws_id,
                user_id=user_id,
                auth_code_hash=_hash_invite_token(raw_code),
                code_expires_at=now + timedelta(minutes=5),
                now=now,
            )
            if approved is None:
                msg = "OAuth authorization request not found or expired"
                raise ValueError(msg)
            events.emit(
                c,
                workspace_id=ws_id,
                event_type="mcp_oauth.authorized",
                entity_type="mcp_oauth_grant",
                entity_id=uuid.UUID(str(approved["id"])),
                payload={"client_id": approved["client_id"], "user_id": str(user_id)},
                actor_user_id=user_id,
            )
        return {
            "redirect_uri": str(approved["redirect_uri"]),
            "code": raw_code,
            "state": approved.get("state"),
        }

    if conn is not None:
        return _run(conn)
    with db.get_connection() as managed_conn:
        return _run(managed_conn)


def load_oauth_authorization_code(
    conn: psycopg.Connection[Any] | None = None,
    *,
    client_id: str,
    code: str,
) -> dict[str, Any] | None:
    """Load an unused, unexpired OAuth authorization code grant."""
    now = datetime.now(UTC)
    code_hash = _hash_invite_token(code)
    if conn is not None:
        return db.get_oauth_grant_by_code_hash(
            conn, client_id=client_id, auth_code_hash=code_hash, now=now
        )
    with db.get_connection() as managed_conn:
        return db.get_oauth_grant_by_code_hash(
            managed_conn, client_id=client_id, auth_code_hash=code_hash, now=now
        )


def _mint_oauth_token_pair(
    *,
    scopes: list[str],
) -> tuple[str, str, datetime, datetime]:
    now = datetime.now(UTC)
    access_token = f"macy_oauth_{secrets.token_urlsafe(32)}"
    refresh_token = f"macy_ref_{secrets.token_urlsafe(32)}"
    return (
        access_token,
        refresh_token,
        now + timedelta(hours=1),
        now + timedelta(days=30),
    )


def exchange_oauth_authorization_code(
    conn: psycopg.Connection[Any] | None = None,
    *,
    workspace_id: uuid.UUID,
    grant_id: uuid.UUID,
    scopes: list[str],
) -> dict[str, Any]:
    """Exchange a single-use authorization code for OAuth access + refresh tokens."""
    access_tok, refresh_tok, access_exp, refresh_exp = _mint_oauth_token_pair(scopes=scopes)
    now = datetime.now(UTC)

    def _run(c: psycopg.Connection[Any]) -> dict[str, Any]:
        with c.transaction():
            exchanged = db.exchange_oauth_code_for_tokens(
                c,
                workspace_id=workspace_id,
                grant_id=grant_id,
                access_token_hash=_hash_invite_token(access_tok),
                access_expires_at=access_exp,
                refresh_token_hash=_hash_invite_token(refresh_tok),
                refresh_expires_at=refresh_exp,
                now=now,
            )
            if exchanged is None:
                msg = "Authorization code already used or revoked"
                raise ValueError(msg)
        return {
            "access_token": access_tok,
            "refresh_token": refresh_tok,
            "expires_in": 3600,
            "scopes": scopes,
        }

    if conn is not None:
        return _run(conn)
    with db.get_connection() as managed_conn:
        return _run(managed_conn)


def load_oauth_refresh_token(
    conn: psycopg.Connection[Any] | None = None,
    *,
    client_id: str,
    refresh_token: str,
) -> dict[str, Any] | None:
    """Load an active OAuth grant matching a refresh token.

    A replayed (already rotated) refresh token revokes the whole grant (H1-05).
    """
    now = datetime.now(UTC)
    ref_hash = _hash_invite_token(refresh_token)

    def _run(c: psycopg.Connection[Any]) -> dict[str, Any] | None:
        grant = db.get_oauth_grant_by_refresh_hash(
            c, client_id=client_id, refresh_token_hash=ref_hash, now=now
        )
        if grant is None:
            with c.transaction():
                db.revoke_oauth_grant_by_token_hash(c, token_hash=ref_hash, revoked_at=now)
        return grant

    if conn is not None:
        return _run(conn)
    with db.get_connection() as managed_conn:
        return _run(managed_conn)


def exchange_oauth_refresh_token(  # noqa: PLR0913
    conn: psycopg.Connection[Any] | None = None,
    *,
    workspace_id: uuid.UUID,
    grant_id: uuid.UUID,
    old_refresh_token: str,
    scopes: list[str],
) -> dict[str, Any]:
    """Rotate OAuth access and refresh tokens atomically."""
    access_tok, refresh_tok, access_exp, refresh_exp = _mint_oauth_token_pair(scopes=scopes)
    old_hash = _hash_invite_token(old_refresh_token)

    def _run(c: psycopg.Connection[Any]) -> dict[str, Any]:
        with c.transaction():
            rotated = db.rotate_oauth_tokens(
                c,
                workspace_id=workspace_id,
                grant_id=grant_id,
                old_refresh_hash=old_hash,
                access_token_hash=_hash_invite_token(access_tok),
                access_expires_at=access_exp,
                refresh_token_hash=_hash_invite_token(refresh_tok),
                refresh_expires_at=refresh_exp,
            )
            if rotated is None:
                msg = "Refresh token already rotated or revoked"
                raise ValueError(msg)
        return {
            "access_token": access_tok,
            "refresh_token": refresh_tok,
            "expires_in": 3600,
            "scopes": scopes,
        }

    if conn is not None:
        return _run(conn)
    with db.get_connection() as managed_conn:
        return _run(managed_conn)


def verify_oauth_access_token(
    conn: psycopg.Connection[Any] | None = None,
    *,
    raw_token: str,
) -> dict[str, Any] | None:
    """Verify a macy_oauth_... Bearer token and return user/workspace/role if active."""
    clean = raw_token.strip()
    if not clean.startswith("macy_oauth_"):
        return None
    now = datetime.now(UTC)
    tok_hash = _hash_invite_token(clean)

    def _run(c: psycopg.Connection[Any]) -> dict[str, Any] | None:
        row = db.get_active_oauth_access_token(c, access_token_hash=tok_hash, now=now)
        if row is None or not _is_remote_mcp_enabled(row.get("workspace_config")):
            return None
        return {
            "token_id": uuid.UUID(str(row["grant_id"])),
            "client_id": str(row["client_id"]),
            "workspace_id": uuid.UUID(str(row["workspace_id"])),
            "user_id": uuid.UUID(str(row["user_id"])),
            "email": str(row["email"]).strip().lower(),
            "role": normalize_workspace_role(str(row["role"])),
            "scopes": list(row.get("scopes") or []),
            "expires_at": int(row["access_expires_at"].timestamp()),
        }

    if conn is not None:
        return _run(conn)
    with db.get_connection() as managed_conn:
        return _run(managed_conn)


def revoke_oauth_token(
    conn: psycopg.Connection[Any] | None = None,
    *,
    raw_token: str,
) -> None:
    """Revoke an OAuth grant by access or refresh token."""
    tok_hash = _hash_invite_token(raw_token.strip())
    now = datetime.now(UTC)

    def _run(c: psycopg.Connection[Any]) -> None:
        with c.transaction():
            db.revoke_oauth_grant_by_token_hash(c, token_hash=tok_hash, revoked_at=now)

    if conn is not None:
        _run(conn)
        return
    with db.get_connection() as managed_conn:
        _run(managed_conn)


def get_workspace_for_member(
    conn: psycopg.Connection[Any] | None = None,
    *,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
) -> dict[str, Any]:
    """Retrieve workspace details ensuring caller holds membership (F01 AC3)."""
    if conn is not None:
        return _execute_get_workspace_for_member(conn, workspace_id=workspace_id, user_id=user_id)
    with db.get_connection() as managed_conn:
        return _execute_get_workspace_for_member(
            managed_conn, workspace_id=workspace_id, user_id=user_id
        )


def _execute_get_workspace_for_member(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
) -> dict[str, Any]:
    require_member(conn, workspace_id=workspace_id, user_id=user_id)
    workspace = db.get_workspace(conn, workspace_id=workspace_id)
    if workspace is None:
        raise ValueError(f"Workspace {workspace_id} not found")
    return workspace


SUPPORTED_UI_LOCALES = frozenset({"pt-BR", "en-US"})


def set_user_ui_locale(
    conn: psycopg.Connection[Any] | None = None,
    *,
    user_id: uuid.UUID,
    ui_locale: str,
    workspace_id: uuid.UUID | None = None,
) -> None:
    """Update preferred UI locale for a user and record audit event if in workspace."""
    if ui_locale not in SUPPORTED_UI_LOCALES:
        msg = (
            f"Unsupported UI locale '{ui_locale}'. "
            f"Supported locales: {sorted(SUPPORTED_UI_LOCALES)}"
        )
        raise ValueError(msg)
    if conn is not None:
        _execute_set_user_ui_locale(
            conn, user_id=user_id, ui_locale=ui_locale, workspace_id=workspace_id
        )
        return
    with db.get_connection() as managed_conn:
        _execute_set_user_ui_locale(
            managed_conn, user_id=user_id, ui_locale=ui_locale, workspace_id=workspace_id
        )


def _execute_set_user_ui_locale(
    conn: psycopg.Connection[Any],
    *,
    user_id: uuid.UUID,
    ui_locale: str,
    workspace_id: uuid.UUID | None = None,
) -> None:
    db.update_user_ui_locale(conn, user_id=user_id, ui_locale=ui_locale)
    if workspace_id is not None:
        events.emit(
            conn,
            workspace_id=workspace_id,
            event_type="user.locale_updated",
            entity_type="user",
            entity_id=user_id,
            payload={"ui_locale": ui_locale},
            actor_user_id=user_id,
        )


LOCALE_RE = re.compile(r"^[a-z]{2}-[A-Z]{2}$")
MARKET_RE = re.compile(r"^[A-Z]{2}$")
CRON_FIELD_LIMITS: tuple[tuple[str, int, int], ...] = (
    ("minute", 0, 59),
    ("hour", 0, 23),
    ("day_of_month", 1, 31),
    ("month", 1, 12),
    ("day_of_week", 0, 7),
)
DEFAULT_PER_ARTICLE_MONTHLY_USD = Decimal("6.00")
DEFAULT_FIXED_RESEARCH_MONTHLY_USD = Decimal("10.00")
# Image briefs add about 10-15% to a draft's LLM tokens (M18-06 design §9); midpoint.
# The fake-LLM fixture measured about +17% for the writer; revise after the live eval.
IMAGE_BRIEFS_PER_ARTICLE_FACTOR = Decimal("1.125")


_DEPTH_RESEARCH_MULTIPLIERS: dict[str, Decimal] = {
    "shallow": Decimal("0.60"),
    "standard": Decimal("1.00"),
    "deep": Decimal("1.80"),
}
_DEPTH_PER_ARTICLE_DELTA_USD: dict[str, Decimal] = {
    "shallow": Decimal("-0.50"),
    "standard": Decimal("0.00"),
    "deep": Decimal("1.50"),
}


def estimate_monthly_cost(  # noqa: PLR0913
    articles_per_week: int,
    *,
    per_article_monthly_usd: Decimal = DEFAULT_PER_ARTICLE_MONTHLY_USD,
    fixed_research_monthly_usd: Decimal = DEFAULT_FIXED_RESEARCH_MONTHLY_USD,
    candidate_themes_count: int = 10,
    research_depth: str = "standard",
    image_briefs: bool = True,
) -> Decimal:
    """Estimate monthly cost in USD across weekly volume, theme pool (5-30), depth and images."""
    if (
        isinstance(articles_per_week, bool)
        or not isinstance(articles_per_week, int)
        or not (1 <= articles_per_week <= 20)
    ):
        msg = "articles_per_week must be an integer between 1 and 20"
        raise ValueError(msg)
    if (
        isinstance(candidate_themes_count, bool)
        or not isinstance(candidate_themes_count, int)
        or not (5 <= candidate_themes_count <= 30)
    ):
        msg = "candidate_themes_count must be an integer between 5 and 30"
        raise ValueError(msg)
    norm_depth = str(research_depth).strip().lower()
    if norm_depth not in _DEPTH_RESEARCH_MULTIPLIERS:
        msg = f"Invalid research_depth '{research_depth}': expected shallow, standard, or deep"
        raise ValueError(msg)

    effective_per_article = max(
        Decimal("1.00"),
        per_article_monthly_usd + _DEPTH_PER_ARTICLE_DELTA_USD[norm_depth],
    )
    if image_briefs:
        effective_per_article *= IMAGE_BRIEFS_PER_ARTICLE_FACTOR
    pool_factor = Decimal(candidate_themes_count) / Decimal(10)
    research_component = (
        fixed_research_monthly_usd * pool_factor * _DEPTH_RESEARCH_MULTIPLIERS[norm_depth]
    )
    total = Decimal(articles_per_week) * effective_per_article + research_component
    return max(Decimal("0.01"), total.quantize(Decimal("0.01")))


@_authorized
def estimate_campaign_cost(  # noqa: PLR0913
    conn: psycopg.Connection[Any] | None = None,
    *,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
    articles_per_week: int,
    candidate_themes_count: int = 10,
    research_depth: str = "standard",
    image_briefs: bool = True,
) -> dict[str, Any]:
    """Rough monthly estimate at fixed rates for the Campaign form; no LLM call (M18-06 S11).

    `cost_tracked` is false unless the `llm` app runs would use reports the real cost of
    each call (OpenRouter), so the monthly cap may not count the spend (design §8). With no
    app, runs fall back to OpenRouter like `llm._resolve_llm_adapter`.
    """
    estimate = estimate_monthly_cost(
        articles_per_week,
        candidate_themes_count=candidate_themes_count,
        research_depth=research_depth,
        image_briefs=image_briefs,
    )
    if conn is None:
        with db.get_connection() as managed_conn:
            tracked = _llm_reports_real_cost(managed_conn, workspace_id)
    else:
        tracked = _llm_reports_real_cost(conn, workspace_id)
    del user_id
    return {"estimate_usd": str(estimate), "basis": "fixed_rates", "cost_tracked": tracked}


def _llm_reports_real_cost(conn: psycopg.Connection[Any], workspace_id: uuid.UUID) -> bool:
    """True when the `llm` app runs would use (OpenRouter when none is set) reports real cost."""
    from engine.integrations.openrouter import OpenRouterLLM

    llm = effective_integration(conn, workspace_id=workspace_id, port="llm")
    plugin_cls = get_plugin("llm", llm["plugin"]) if llm else OpenRouterLLM
    return bool(getattr(plugin_cls, "reports_real_cost", False))


def _validate_cron_atom(atom: str, field_name: str, min_val: int, max_val: int) -> None:
    base = atom
    if "/" in atom:
        base, step_str = atom.split("/", 1)
        if not step_str.isdigit() or int(step_str) < 1:
            msg = f"Invalid cron step in {field_name}: '{atom}'"
            raise ValueError(msg)

    if base == "*":
        return

    if "-" in base:
        start_s, end_s = base.split("-", 1)
        if not (start_s.isdigit() and end_s.isdigit()):
            msg = f"Invalid cron range in {field_name}: '{atom}'"
            raise ValueError(msg)
        start_v, end_v = int(start_s), int(end_s)
        if start_v > end_v or start_v < min_val or end_v > max_val:
            msg = f"Out-of-bounds cron range in {field_name}: '{atom}'"
            raise ValueError(msg)
        return

    if not base.isdigit() or not (min_val <= int(base) <= max_val):
        msg = f"Invalid cron value in {field_name}: '{atom}'"
        raise ValueError(msg)


def validate_cron_expression(cron_expr: str) -> str:
    """Validate a standard 5-field cron schedule expression."""
    cleaned = cron_expr.strip()
    parts = cleaned.split()
    if len(parts) != 5:
        msg = f"Invalid cron schedule '{cron_expr}': expected 5 fields"
        raise ValueError(msg)

    for part, (field_name, min_val, max_val) in zip(parts, CRON_FIELD_LIMITS, strict=True):
        for atom in part.split(","):
            _validate_cron_atom(atom, field_name, min_val, max_val)

    return cleaned


def _parse_positive_cap(value: Decimal | float | int | str | None, label: str) -> Decimal:
    if value is None or isinstance(value, bool):
        msg = f"Missing required spend cap: {label}"
        raise ValueError(msg)
    raw_str = str(value).strip()
    if not raw_str:
        msg = f"Missing required spend cap: {label}"
        raise ValueError(msg)
    try:
        dec = Decimal(raw_str)
    except InvalidOperation as exc:
        msg = f"Invalid spend cap for {label}: '{value}'"
        raise ValueError(msg) from exc
    if not dec.is_finite() or dec <= Decimal("0"):
        msg = f"Spend cap {label} must be greater than 0"
        raise ValueError(msg)
    return dec.quantize(Decimal("0.01"))


def _validate_spend_caps(
    monthly_cap_usd: Decimal | float | int | str | None,
    run_cap_usd: Decimal | float | int | str | None,
) -> tuple[Decimal, Decimal]:
    monthly = _parse_positive_cap(monthly_cap_usd, "monthly_cap_usd")
    run_cap = _parse_positive_cap(run_cap_usd, "run_cap_usd")
    if run_cap > monthly:
        msg = "run_cap_usd must be less than or equal to monthly_cap_usd"
        raise ValueError(msg)
    return monthly, run_cap


def _validate_locale_with_plugins(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    locale: str,
    market: str,
) -> None:
    targets: list[tuple[str, str, dict[str, Any]]] = []
    for port in db.list_effective_integration_ports(conn, workspace_id=workspace_id):
        row = cast(
            "dict[str, Any]", effective_integration(conn, workspace_id=workspace_id, port=port)
        )
        targets.append((port, str(row["plugin"]), dict(row["settings"] or {})))
    if not targets:
        targets = [("llm", "openrouter", {})]

    for port, plugin_name, settings_dict in targets:
        plugin_cls = get_plugin(port, plugin_name)
        configured_locales = settings_dict.get("supported_locales")
        if isinstance(configured_locales, list):
            supported = tuple(str(x) for x in configured_locales)
        else:
            supported = getattr(plugin_cls, "SUPPORTED_LOCALES", DEFAULT_SUPPORTED_LOCALES)
        if locale not in supported:
            raise UnsupportedLocale(plugin=plugin_name, locale=locale, market=market)


def _campaign_snapshot(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": str(row["id"]),
        "name": str(row["name"]),
        "locale": str(row["locale"]),
        "market": str(row["market"]),
        "articles_per_week": int(row["articles_per_week"]),
        "schedule_cron": str(row["schedule_cron"]),
        "monthly_cap_usd": f"{Decimal(str(row['monthly_cap_usd'])):.2f}",
        "run_cap_usd": f"{Decimal(str(row['run_cap_usd'])):.2f}",
        "config": dict(row["config"]),
    }


def get_active_campaign(
    conn: psycopg.Connection[Any] | None = None,
    *,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
) -> dict[str, Any] | None:
    """Return the active campaign for a workspace, verifying membership."""
    if conn is not None:
        return _execute_get_active_campaign(conn, workspace_id=workspace_id, user_id=user_id)
    with db.get_connection() as managed_conn:
        return _execute_get_active_campaign(
            managed_conn, workspace_id=workspace_id, user_id=user_id
        )


def _execute_get_active_campaign(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
) -> dict[str, Any] | None:
    require_member(conn, workspace_id=workspace_id, user_id=user_id)
    campaigns = db.list_campaigns(conn, workspace_id=workspace_id)
    return campaigns[0] if campaigns else None


@_authorized
def save_campaign(  # noqa: PLR0913
    conn: psycopg.Connection[Any] | None = None,
    *,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
    locale: str,
    market: str,
    articles_per_week: int,
    schedule_cron: str,
    monthly_cap_usd: Decimal | float | int | str | None,
    run_cap_usd: Decimal | float | int | str | None,
    config: CampaignConfig | dict[str, Any] | None = None,
    name: str = "Default Campaign",
    campaign_id: uuid.UUID | None = None,
) -> dict[str, Any]:
    """Create or update a campaign with full validation and audit event (F02 AC1-AC5)."""
    payload: dict[str, Any] = {
        "workspace_id": workspace_id,
        "user_id": user_id,
        "locale": locale,
        "market": market,
        "articles_per_week": articles_per_week,
        "schedule_cron": schedule_cron,
        "monthly_cap_usd": monthly_cap_usd,
        "run_cap_usd": run_cap_usd,
        "config": config,
        "name": name,
        "campaign_id": campaign_id,
    }
    if conn is not None:
        return _execute_save_campaign(conn, payload)
    with db.get_connection() as managed_conn:
        return _execute_save_campaign(managed_conn, payload)


def _resolve_existing_campaign(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    campaign_id: uuid.UUID | None,
) -> dict[str, Any] | None:
    if campaign_id is not None:
        existing = db.get_campaign(conn, workspace_id=workspace_id, campaign_id=campaign_id)
        if existing is None:
            msg = f"Campaign {campaign_id} not found in workspace {workspace_id}"
            raise ValueError(msg)
        return existing

    campaigns = db.list_campaigns(conn, workspace_id=workspace_id)
    return campaigns[0] if campaigns else None


def _execute_save_campaign(
    conn: psycopg.Connection[Any],
    params: dict[str, Any],
) -> dict[str, Any]:
    workspace_id: uuid.UUID = params["workspace_id"]
    user_id: uuid.UUID = params["user_id"]
    locale = str(params["locale"])
    market = str(params["market"])
    articles_per_week: int = params["articles_per_week"]
    schedule_cron = str(params["schedule_cron"])
    config = params["config"]
    campaign_id: uuid.UUID | None = params["campaign_id"]

    _execute_require_role(
        conn,
        workspace_id=workspace_id,
        user_id=user_id,
        allowed_roles=("admin",),
        action="saving campaigns",
    )

    clean_name = str(params["name"]).strip()
    if not clean_name:
        msg = "Campaign name must not be empty"
        raise ValueError(msg)
    if not LOCALE_RE.match(locale):
        msg = f"Invalid locale format '{locale}': expected BCP-47 ll-CC (e.g. pt-BR, en-US)"
        raise ValueError(msg)
    if not MARKET_RE.match(market):
        msg = f"Invalid market format '{market}': expected ISO-3166 2-letter code (e.g. BR, US)"
        raise ValueError(msg)

    _validate_locale_with_plugins(conn, workspace_id=workspace_id, locale=locale, market=market)
    estimate_monthly_cost(articles_per_week)
    valid_cron = validate_cron_expression(schedule_cron)
    monthly_dec, run_dec = _validate_spend_caps(params["monthly_cap_usd"], params["run_cap_usd"])

    validated_cfg = (
        config
        if isinstance(config, CampaignConfig)
        else CampaignConfig.model_validate(config)
        if config is not None
        else CampaignConfig()
    )
    cfg_dict = validated_cfg.model_dump()

    existing = _resolve_existing_campaign(conn, workspace_id=workspace_id, campaign_id=campaign_id)

    if existing is None:
        target_id = db.create_campaign(
            conn,
            workspace_id=workspace_id,
            name=clean_name,
            locale=locale,
            market=market,
            articles_per_week=articles_per_week,
            schedule_cron=valid_cron,
            monthly_cap_usd=monthly_dec,
            run_cap_usd=run_dec,
            config=cfg_dict,
            config_schema_version=validated_cfg.schema_version,
            created_by=user_id,
        )
    else:
        target_id = uuid.UUID(str(existing["id"]))
        db.update_campaign(
            conn,
            workspace_id=workspace_id,
            campaign_id=target_id,
            name=clean_name,
            locale=locale,
            market=market,
            articles_per_week=articles_per_week,
            schedule_cron=valid_cron,
            monthly_cap_usd=monthly_dec,
            run_cap_usd=run_dec,
            config=cfg_dict,
            config_schema_version=validated_cfg.schema_version,
            updated_by=user_id,
        )

    saved = db.get_campaign(conn, workspace_id=workspace_id, campaign_id=target_id)
    if saved is None:
        msg = f"Failed to load saved campaign {target_id}"
        raise RuntimeError(msg)

    events.emit(
        conn,
        workspace_id=workspace_id,
        event_type="settings.changed",
        entity_type="campaign",
        entity_id=target_id,
        payload={
            "before": _campaign_snapshot(existing) if existing is not None else None,
            "after": _campaign_snapshot(saved),
        },
        actor_user_id=user_id,
    )
    return saved


def _brand_snapshot(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": str(row["id"]),
        "version": int(row["version"]),
        "is_current": bool(row["is_current"]),
        "schema_version": int(row["schema_version"]),
        "payload": dict(row["payload"]),
    }


def current_brand(
    conn: psycopg.Connection[Any] | None = None,
    *,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
) -> dict[str, Any] | None:
    """Return the current brand profile for a workspace, verifying membership (F03 AC1)."""
    if conn is not None:
        return _execute_current_brand(conn, workspace_id=workspace_id, user_id=user_id)
    with db.get_connection() as managed_conn:
        return _execute_current_brand(managed_conn, workspace_id=workspace_id, user_id=user_id)


def _execute_current_brand(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
) -> dict[str, Any] | None:
    require_member(conn, workspace_id=workspace_id, user_id=user_id)
    return db.get_current_brand_profile(conn, workspace_id=workspace_id)


def save_brand(
    conn: psycopg.Connection[Any] | None = None,
    *,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
    profile: BrandProfile | dict[str, Any],
) -> dict[str, Any]:
    """Validate and save a new brand profile version in one transaction (F03 AC1, AC3)."""
    if conn is not None:
        return _execute_save_brand(
            conn,
            workspace_id=workspace_id,
            user_id=user_id,
            profile=profile,
        )
    with db.get_connection() as managed_conn:
        return _execute_save_brand(
            managed_conn,
            workspace_id=workspace_id,
            user_id=user_id,
            profile=profile,
        )


def _execute_save_brand(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
    profile: BrandProfile | dict[str, Any],
) -> dict[str, Any]:
    _execute_require_role(
        conn,
        workspace_id=workspace_id,
        user_id=user_id,
        allowed_roles=("admin",),
        action="updating brand profile",
    )
    validated = (
        profile if isinstance(profile, BrandProfile) else BrandProfile.model_validate(profile)
    )
    payload_dict = validated.model_dump()

    with conn.transaction():
        previous = db.get_current_brand_profile(conn, workspace_id=workspace_id)
        saved = db.save_brand_profile(
            conn,
            workspace_id=workspace_id,
            payload=payload_dict,
            schema_version=validated.schema_version,
            created_by=user_id,
        )
        events.emit(
            conn,
            workspace_id=workspace_id,
            event_type="settings.changed",
            entity_type="brand_profile",
            entity_id=uuid.UUID(str(saved["id"])),
            payload={
                "before": _brand_snapshot(previous) if previous is not None else None,
                "after": _brand_snapshot(saved),
            },
            actor_user_id=user_id,
        )
    return saved


def _yaml_error_place(exc: Exception) -> str:
    """Say where YAML is wrong; an open quote or bracket is found later than it starts."""
    end, start = getattr(exc, "problem_mark", None), getattr(exc, "context_mark", None)
    if end is None:
        return ": a date, a number or a character in it is not valid"
    place = f" at line {end.line + 1}, column {end.column + 1}"
    if start is None:
        return place
    return f"{place}, in the part that starts at line {start.line + 1}, column {start.column + 1}"


def _parse_brand_fixture_yaml(yaml_text: str) -> BrandProfile:
    try:
        raw_data = yaml.safe_load(yaml_text)
    except (yaml.YAMLError, ValueError) as exc:  # PyYAML: ValueError on a wrong `!!int`
        # The text of `exc` can quote the YAML.
        msg = f"Invalid brand fixture YAML{_yaml_error_place(exc)}"
        raise ValueError(msg) from exc
    if not isinstance(raw_data, dict):
        msg = "Brand fixture must be a YAML mapping"
        raise ValueError(msg)
    return BrandProfile.model_validate(raw_data)


def import_brand_fixture_yaml(
    conn: psycopg.Connection[Any] | None = None,
    *,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
    yaml_text: str,
) -> dict[str, Any]:
    """Validate a BrandProfile YAML string and persist a new brand version (ADR-032)."""
    profile = _parse_brand_fixture_yaml(yaml_text)
    return save_brand(conn, workspace_id=workspace_id, user_id=user_id, profile=profile)


def export_brand_fixture_yaml(
    conn: psycopg.Connection[Any] | None = None,
    *,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
) -> str:
    """Export the current workspace BrandProfile as formatted YAML (ADR-032)."""
    current = current_brand(conn, workspace_id=workspace_id, user_id=user_id)
    if current is None:
        msg = "No brand profile is saved for this workspace"
        raise ValueError(msg)
    profile = BrandProfile.model_validate(current["payload"])
    return str(yaml.safe_dump(profile.model_dump(mode="json"), allow_unicode=True, sort_keys=False))


def seed_brand(
    conn: psycopg.Connection[Any] | None = None,
    *,
    workspace_slug: str,
    fixture_path: str | Path | None = None,
) -> dict[str, Any]:
    """Seed brand profile from a YAML fixture file for a workspace (F03 AC4)."""
    if conn is not None:
        return _execute_seed_brand(
            conn,
            workspace_slug=workspace_slug,
            fixture_path=fixture_path,
        )
    with db.get_connection() as managed_conn:
        return _execute_seed_brand(
            managed_conn,
            workspace_slug=workspace_slug,
            fixture_path=fixture_path,
        )


def _execute_seed_brand(
    conn: psycopg.Connection[Any],
    *,
    workspace_slug: str,
    fixture_path: str | Path | None,
) -> dict[str, Any]:
    workspace = db.get_workspace_by_slug(conn, slug=workspace_slug)
    if workspace is None:
        msg = f"Workspace with slug '{workspace_slug}' does not exist"
        raise ValueError(msg)

    ws_id = uuid.UUID(str(workspace["workspace_id"]))
    owner = db.get_workspace_owner(conn, workspace_id=ws_id)
    if owner is None:
        msg = f"Workspace '{workspace_slug}' has no owner membership; run add-owner first"
        raise ValueError(msg)

    resolved_path = config.resolve_brand_fixture_path(fixture_path)
    if not resolved_path.is_file():
        msg = f"Fixture file not found: {resolved_path}"
        raise ValueError(msg)

    profile = BrandProfile.model_validate(config.load_brand_fixture_dict(resolved_path))
    return _execute_save_brand(
        conn,
        workspace_id=ws_id,
        user_id=uuid.UUID(str(owner["user_id"])),
        profile=profile,
    )


DOMAIN_RE = re.compile(r"^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?(?:\.[a-z0-9-]+)+$")
URL_RE = re.compile(r"^https?://[^\s/$.?#].[^\s]*$", re.IGNORECASE)
VALID_FETCH_MODES = frozenset({"feed", "site_search"})
VALID_SOURCE_ROLES = frozenset({"news", "company", "data", "management"})
VALID_SOURCE_TIERS = frozenset({1, 2, 3})
VALID_FEED_ROOT_TAGS = frozenset({"rss", "feed", "rdf", "urlset", "sitemapindex"})


def _validate_source_domain(domain: str | None) -> str:
    clean = (domain or "").strip().lower()
    if not clean or not DOMAIN_RE.match(clean):
        msg = "Invalid or missing source domain: expected bare lowercase domain"
        raise ValueError(msg)
    return clean


def _validate_source_url(url: str | None) -> str:
    clean = (url or "").strip()
    if not clean or not URL_RE.match(clean):
        msg = "Source URL must be a valid http(s) URL"
        raise ValueError(msg)
    return clean


def _validate_source_tier_and_role(tier: int | None, role: str | None) -> tuple[int, str]:
    if isinstance(tier, bool) or not isinstance(tier, int) or tier not in VALID_SOURCE_TIERS:
        msg = "Source tier is required and must be 1, 2, or 3"
        raise ValueError(msg)
    clean_role = (role or "").strip().lower()
    if clean_role not in VALID_SOURCE_ROLES:
        msg = f"Source role is required and must be one of {sorted(VALID_SOURCE_ROLES)}"
        raise ValueError(msg)
    return tier, clean_role


def _validate_source_locales(locales: list[str] | None) -> list[str]:
    if not locales:
        msg = "Source locales must not be empty"
        raise ValueError(msg)
    cleaned: list[str] = []
    for loc in locales:
        s = str(loc).strip()
        if not LOCALE_RE.match(s):
            msg = f"Invalid source locale '{loc}': expected BCP-47 ll-CC"
            raise ValueError(msg)
        cleaned.append(s)
    return cleaned


def _validate_and_fetch_feed(
    feed_url: str | None,
    *,
    should_fetch: bool,
) -> tuple[str, bool | None, datetime | None]:
    clean_feed = (feed_url or "").strip()
    if not clean_feed or not URL_RE.match(clean_feed):
        msg = "Valid feed_url is required when fetch_mode is 'feed'"
        raise ValueError(msg)
    if not should_fetch:
        return clean_feed, None, None

    shown = safe_http.origin_only(clean_feed)
    try:
        resp = safe_http.safe_request("GET", clean_feed)
    except (safe_http.SafeHTTPError, OSError) as exc:
        msg = f"Feed fetch failed for '{shown}': {exc}"
        raise ValueError(msg) from exc

    if resp.status_code >= 400:
        msg = f"Feed URL '{shown}' returned HTTP {resp.status_code}"
        raise ValueError(msg)

    try:
        root = ET.fromstring(resp.text.strip())  # noqa: S314
    except ET.ParseError as exc:
        msg = f"Invalid feed XML at '{shown}': {exc}"
        raise ValueError(msg) from exc

    root_tag = root.tag.split("}")[-1].lower()
    if root_tag not in VALID_FEED_ROOT_TAGS:
        msg = f"Unrecognized feed root element '<{root_tag}>' at '{shown}'"
        raise ValueError(msg)

    return clean_feed, True, datetime.now(UTC)


def _validate_source_fields(
    params: dict[str, Any],
    *,
    fetch_feed: bool = True,
) -> dict[str, Any]:
    clean_name = str(params.get("name") or "").strip()
    if not clean_name:
        msg = "Source name must not be empty"
        raise ValueError(msg)

    fetch_mode = str(params.get("fetch_mode") or "").strip()
    if fetch_mode not in VALID_FETCH_MODES:
        msg = f"Invalid fetch_mode '{fetch_mode}': expected 'feed' or 'site_search'"
        raise ValueError(msg)

    clean_domain = _validate_source_domain(params.get("domain"))
    clean_url = _validate_source_url(params.get("url"))
    valid_tier, valid_role = _validate_source_tier_and_role(params.get("tier"), params.get("role"))
    valid_locales = _validate_source_locales(params.get("locales"))
    enabled = bool(params.get("enabled", True))

    feed_url: str | None = None
    last_fetch_ok: bool | None = None
    last_fetched_at: datetime | None = None
    if fetch_mode == "feed":
        feed_url, last_fetch_ok, last_fetched_at = _validate_and_fetch_feed(
            params.get("feed_url"),
            should_fetch=enabled and fetch_feed,
        )

    raw_topics = params.get("topics") or []
    clean_topics = [str(t).strip() for t in raw_topics if str(t).strip()]

    return {
        "name": clean_name,
        "domain": clean_domain,
        "url": clean_url,
        "feed_url": feed_url,
        "fetch_mode": fetch_mode,
        "tier": valid_tier,
        "role": valid_role,
        "locales": valid_locales,
        "topics": clean_topics,
        "enabled": enabled,
        "last_fetch_ok": last_fetch_ok,
        "last_fetched_at": last_fetched_at,
    }


def _source_snapshot(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": str(row["id"]),
        "workspace_id": str(row["workspace_id"]) if row.get("workspace_id") is not None else None,
        "name": str(row["name"]),
        "domain": str(row["domain"]),
        "url": safe_http.origin_only(str(row["url"])),
        "feed_url": safe_http.origin_only(str(row["feed_url"]))
        if row.get("feed_url") is not None
        else None,
        "fetch_mode": str(row["fetch_mode"]),
        "tier": int(row["tier"]),
        "role": str(row["role"]),
        "locales": list(row["locales"]),
        "topics": list(row["topics"]),
        "enabled": bool(row["enabled"]),
        # A shared row, but the choice holds for the acting workspace only.
        **({"scope": "workspace"} if row.get("workspace_id") is None else {}),
    }


def _emit_source_event(
    conn: psycopg.Connection[Any],
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
    before: dict[str, Any] | None,
    after: dict[str, Any],
) -> None:
    """Audit a source write; the flags show a URL change that masking hides."""
    old = before or {}
    events.emit(
        conn,
        workspace_id=workspace_id,
        event_type="settings.changed",
        entity_type="source",
        entity_id=uuid.UUID(str(after["id"])),
        payload={
            "before": _source_snapshot(before) if before is not None else None,
            "after": _source_snapshot(after),
            "url_changed": old.get("url") != after["url"],
            "feed_url_changed": old.get("feed_url") != after["feed_url"],
        },
        actor_user_id=user_id,
    )


def list_sources(
    conn: psycopg.Connection[Any] | None = None,
    *,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
    include_shared: bool = True,
) -> list[dict[str, Any]]:
    """List sources visible to a workspace, verifying membership (F04)."""
    if conn is not None:
        return _execute_list_sources(
            conn,
            workspace_id=workspace_id,
            user_id=user_id,
            include_shared=include_shared,
        )
    with db.get_connection() as managed_conn:
        return _execute_list_sources(
            managed_conn,
            workspace_id=workspace_id,
            user_id=user_id,
            include_shared=include_shared,
        )


def _execute_list_sources(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
    include_shared: bool,
) -> list[dict[str, Any]]:
    workspace = _execute_get_workspace_for_member(conn, workspace_id=workspace_id, user_id=user_id)
    return db.list_sources(
        conn,
        workspace_id=workspace_id,
        industry_pack=str(workspace["industry_pack"]),
        include_shared=include_shared,
    )


@_authorized
def save_source(  # noqa: PLR0913
    conn: psycopg.Connection[Any] | None = None,
    *,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
    name: str,
    domain: str,
    url: str,
    fetch_mode: str,
    tier: int | None,
    role: str | None,
    locales: list[str],
    feed_url: str | None = None,
    topics: list[str] | None = None,
    enabled: bool | None = None,
    source_id: uuid.UUID | None = None,
) -> dict[str, Any]:
    """Create or update a source with feed/domain/role/tier validation (F04 AC1-AC4, AC7)."""
    payload: dict[str, Any] = {
        "workspace_id": workspace_id,
        "user_id": user_id,
        "name": name,
        "domain": domain,
        "url": url,
        "fetch_mode": fetch_mode,
        "tier": tier,
        "role": role,
        "locales": locales,
        "feed_url": feed_url,
        "topics": topics,
        "enabled": enabled,
        "source_id": source_id,
    }
    if conn is not None:
        return _execute_save_source(conn, payload)
    with db.get_connection() as managed_conn:
        return _execute_save_source(managed_conn, payload)


def _get_own_source(
    conn: psycopg.Connection[Any], workspace_id: uuid.UUID, source_id: uuid.UUID
) -> dict[str, Any]:
    """The source to edit; a shared source is refused, because every workspace reads it."""
    source = db.get_source(conn, workspace_id=workspace_id, source_id=source_id)
    if source is None:
        msg = f"Source {source_id} not found in workspace {workspace_id}"
        raise ValueError(msg)
    if source["workspace_id"] is None:
        msg = f"Source {source_id} is shared: a workspace can only switch it on or off"
        raise SharedSourceReadOnly(msg)
    return source


def _lock_source_for_edit(
    conn: psycopg.Connection[Any],
    params: dict[str, Any],
    validated: dict[str, Any],
    *,
    enabled_sent: bool,
) -> dict[str, Any]:
    """Lock the stored source; an omitted `enabled` or `topics` comes from this locked row."""
    workspace_id: uuid.UUID = params["workspace_id"]
    source_id: uuid.UUID = params["source_id"]
    db.lock_source(conn, workspace_id=workspace_id, source_id=source_id)
    locked = db.get_source(conn, workspace_id=workspace_id, source_id=source_id)
    if locked is None:
        msg = f"Source {source_id} not found in workspace {workspace_id}"
        raise ValueError(msg)
    if not enabled_sent:
        validated["enabled"] = bool(locked["enabled"])
    if params["topics"] is None:
        validated["topics"] = list(locked["topics"])
    return locked


def _execute_save_source(
    conn: psycopg.Connection[Any],
    params: dict[str, Any],
) -> dict[str, Any]:
    workspace_id: uuid.UUID = params["workspace_id"]
    user_id: uuid.UUID = params["user_id"]
    source_id: uuid.UUID | None = params["source_id"]

    workspace = _execute_get_workspace_for_member(conn, workspace_id=workspace_id, user_id=user_id)
    _execute_require_role(
        conn,
        workspace_id=workspace_id,
        user_id=user_id,
        allowed_roles=("admin",),
        action="saving sources",
    )
    existing: dict[str, Any] | None = None
    if source_id is not None:
        existing = _get_own_source(conn, workspace_id, source_id)
    enabled_sent = params["enabled"] is not None
    if params["enabled"] is None:
        params["enabled"] = bool(existing["enabled"]) if existing is not None else True
    validated = _validate_source_fields(params)

    try:
        with conn.transaction():
            if existing is not None:
                existing = _lock_source_for_edit(conn, params, validated, enabled_sent=enabled_sent)
            if existing is None:
                saved = db.create_source(
                    conn,
                    workspace_id=workspace_id,
                    industry_pack=str(workspace["industry_pack"]),
                    added_by=user_id,
                    **validated,
                )
            else:
                updated = db.update_source(
                    conn,
                    workspace_id=workspace_id,
                    source_id=source_id,  # type: ignore[arg-type]
                    **validated,
                )
                if updated is None:
                    msg = f"Failed to update source {source_id}"
                    raise RuntimeError(msg)
                saved = updated

            _emit_source_event(conn, workspace_id, user_id, existing, saved)
    except psycopg.errors.UniqueViolation as exc:
        msg = f"Duplicate source domain '{validated['domain']}' already exists"
        raise ValueError(msg) from exc

    return saved


@_authorized
def set_source_enabled(
    conn: psycopg.Connection[Any] | None = None,
    *,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
    source_id: uuid.UUID,
    enabled: bool,
) -> dict[str, Any]:
    """Enable or disable a source and record a settings.changed audit event (F04 AC4).

    A shared source changes for this workspace only.
    """
    if conn is not None:
        return _execute_set_source_enabled(
            conn,
            workspace_id=workspace_id,
            user_id=user_id,
            source_id=source_id,
            enabled=enabled,
        )
    with db.get_connection() as managed_conn:
        return _execute_set_source_enabled(
            managed_conn,
            workspace_id=workspace_id,
            user_id=user_id,
            source_id=source_id,
            enabled=enabled,
        )


def _execute_set_source_enabled(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
    source_id: uuid.UUID,
    enabled: bool,
) -> dict[str, Any]:
    _execute_require_role(
        conn,
        workspace_id=workspace_id,
        user_id=user_id,
        allowed_roles=("admin",),
        action="updating sources",
    )
    with conn.transaction():
        db.lock_source(conn, workspace_id=workspace_id, source_id=source_id)
        existing = db.get_source(conn, workspace_id=workspace_id, source_id=source_id)
        if existing is None:
            msg = f"Source {source_id} not found in workspace {workspace_id}"
            raise ValueError(msg)
        if existing["workspace_id"] is None:
            updated = db.set_shared_source_enabled(
                conn,
                workspace_id=workspace_id,
                source_id=source_id,
                enabled=enabled,
                updated_by=user_id,
            )
            if updated is None:
                msg = f"Source {source_id} not found in workspace {workspace_id}"
                raise ValueError(msg)
        else:
            updated = db.update_source(
                conn,
                workspace_id=workspace_id,
                source_id=source_id,
                name=str(existing["name"]),
                domain=str(existing["domain"]),
                url=str(existing["url"]),
                feed_url=existing.get("feed_url"),
                fetch_mode=str(existing["fetch_mode"]),
                tier=int(existing["tier"]),
                role=str(existing["role"]),
                locales=list(existing["locales"]),
                topics=list(existing["topics"]),
                enabled=enabled,
            )
        if updated is None:
            msg = f"Failed to update source {source_id}"
            raise RuntimeError(msg)

        _emit_source_event(conn, workspace_id, user_id, existing, updated)
    return updated


def seed_sources(
    conn: psycopg.Connection[Any] | None = None,
    *,
    industry_pack: str | None = None,
    packs_dir: Path | str | None = None,
) -> list[dict[str, Any]]:
    """Seed shared pack sources from an industry pack's sources.yaml (F04 AC5)."""
    resolved_pack = industry_pack or config.get_default_industry_pack()
    if conn is not None:
        return _execute_seed_sources(conn, industry_pack=resolved_pack, packs_dir=packs_dir)
    with db.get_connection() as managed_conn:
        return _execute_seed_sources(managed_conn, industry_pack=resolved_pack, packs_dir=packs_dir)


def _execute_seed_sources(
    conn: psycopg.Connection[Any],
    *,
    industry_pack: str,
    packs_dir: Path | str | None,
) -> list[dict[str, Any]]:
    try:
        pack = config.load_industry_pack(industry_pack, base_dir=packs_dir)
    except config.PackValidationError as exc:
        raise ValueError(str(exc)) from exc

    seeded: list[dict[str, Any]] = []
    with conn.transaction():
        for raw_src in pack.sources:
            validated = _validate_source_fields(raw_src, fetch_feed=False)
            row = db.upsert_pack_source(
                conn,
                industry_pack=pack.slug,
                name=validated["name"],
                domain=validated["domain"],
                url=validated["url"],
                feed_url=validated["feed_url"],
                fetch_mode=validated["fetch_mode"],
                tier=validated["tier"],
                role=validated["role"],
                locales=validated["locales"],
                topics=validated["topics"],
                enabled=validated["enabled"],
            )
            seeded.append(row)
    return seeded


def _fetch_verification_records(  # noqa: PLR0913
    src: dict[str, Any],
    fetch_mode: str,
    domain: str,
    since_dt: datetime,
    since_date: date,
    feed_adapter: FeedSourcePort,
    search_adapter: NewsSearchPort | None,
) -> list[ResearchRecord]:
    if fetch_mode == "feed":
        feed_url = str(src.get("feed_url") or "")
        return feed_adapter.fetch_feed(feed_url, since=since_dt)
    if search_adapter is None:
        msg = "No news search app is connected"
        raise ValueError(msg)

    locales = src.get("locales") or ["pt-BR"]
    primary_locale = str(locales[0])
    market = "br" if primary_locale == "pt-BR" else "us"
    raw_topics = src.get("topics") or []
    topics = [str(t).strip() for t in raw_topics if str(t).strip()]
    domain_query = f"site:{domain} {' '.join(topics)}".strip()
    return search_adapter.search(
        domain_query,
        locale=primary_locale,
        market=market,
        since=since_date,
    )


def _compute_dated_records(records: list[ResearchRecord]) -> tuple[int, int, float, str]:
    records_found = len(records)
    if records_found == 0:
        return 0, 0, 0.0, "no_records"

    dated_count = sum(
        1
        for r in records
        if r.published_at is not None
        and getattr(r, "verification_status", None) in ("verified", "inferred")
    )
    dated_pct = round((dated_count / records_found * 100.0), 1)
    status = "ok" if dated_count > 0 else "no_records"
    return records_found, dated_count, dated_pct, status


def _verify_single_source(
    src: dict[str, Any],
    since_dt: datetime,
    since_date: date,
    feed_adapter: FeedSourcePort,
    search_adapter: NewsSearchPort | None,
) -> dict[str, Any]:
    name = str(src.get("name") or src.get("domain") or "")
    domain = str(src.get("domain") or "")
    fetch_mode = str(src.get("fetch_mode") or "site_search")
    enabled = bool(src.get("enabled", True))
    notes = src.get("notes")

    if not enabled:
        return {
            "name": name,
            "domain": domain,
            "fetch_mode": fetch_mode,
            "enabled": False,
            "records_found": 0,
            "dated_records_count": 0,
            "dated_pct": 0.0,
            "status": "disabled",
            "error": None,
            "notes": notes,
        }

    try:
        records = _fetch_verification_records(
            src, fetch_mode, domain, since_dt, since_date, feed_adapter, search_adapter
        )
        records_found, dated_count, dated_pct, status = _compute_dated_records(records)
        error = None
    except Exception as exc:
        records_found, dated_count, dated_pct = 0, 0, 0.0
        status = "error"
        error = str(exc)

    return {
        "name": name,
        "domain": domain,
        "fetch_mode": fetch_mode,
        "enabled": enabled,
        "records_found": records_found,
        "dated_records_count": dated_count,
        "dated_pct": dated_pct,
        "status": status,
        "error": error,
        "notes": notes,
    }


def verify_sources(  # noqa: PLR0913
    conn: psycopg.Connection[Any] | None = None,
    *,
    industry_pack: str | None = None,
    days: int = 30,
    offline: bool = False,
    feed_plugin: FeedSourcePort | None = None,
    search_plugin: NewsSearchPort | None = None,
    packs_dir: Path | str | None = None,
) -> list[dict[str, Any]]:
    """Verify shared seed sources across feed and site_search modes (F04 AC6, M1-12)."""
    del conn
    resolved_pack = industry_pack or config.get_default_industry_pack()
    try:
        pack = config.load_industry_pack(resolved_pack, base_dir=packs_dir)
    except config.PackValidationError as exc:
        raise ValueError(str(exc)) from exc

    if offline:
        from engine.integrations.fakes import FakeFeedSource, FakeNewsSearch

        feed_adapter: FeedSourcePort = feed_plugin or FakeFeedSource()
        search_adapter: NewsSearchPort = search_plugin or FakeNewsSearch()
    else:
        from engine.integrations.brave import BraveNewsSearch
        from engine.integrations.rss import RSSFeedSource

        feed_adapter = feed_plugin or RSSFeedSource()
        search_adapter = search_plugin or BraveNewsSearch()

    since_dt = datetime.now(UTC) - timedelta(days=days)
    since_date = since_dt.date()

    results: list[dict[str, Any]] = []
    for src in pack.sources:
        res = _verify_single_source(src, since_dt, since_date, feed_adapter, search_adapter)
        results.append(res)
    return results


# Check all stops fetching after this long; the rest report a timeout (one request holds a worker).
CHECK_ALL_SECONDS = 60.0


@_authorized
def verify_workspace_sources(
    conn: psycopg.Connection[Any] | None = None,
    *,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
    days: int = 30,
) -> list[dict[str, Any]]:
    """Check that each source the workspace lists returns dated records (Sources › Check all)."""
    if conn is not None:
        return _execute_verify_workspace_sources(
            conn, workspace_id=workspace_id, user_id=user_id, days=days
        )
    with db.get_connection() as managed_conn:
        return _execute_verify_workspace_sources(
            managed_conn, workspace_id=workspace_id, user_id=user_id, days=days
        )


def _execute_verify_workspace_sources(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
    days: int,
) -> list[dict[str, Any]]:
    from engine import pipeline
    from engine.integrations.fakes import FakeFeedSource, FakeNewsSearch
    from engine.integrations.rss import RSSFeedSource

    live = pipeline._is_live_mode(None)

    def resolve(port: str, fallback: Any) -> Any:
        return pipeline._resolve_port_adapter(
            conn,
            workspace_id=workspace_id,
            run_id=None,
            port=port,
            explicit=None,
            offline=None,
            fallback_factory=fallback,
            required_in_live=False,
        )

    # Workspace apps only: a live workspace with no search app gets None, never the env key.
    try:
        feed_adapter = resolve("feed_source", RSSFeedSource if live else FakeFeedSource)
    except ValueError:  # a misconfigured app falls back to the plain feed reader
        feed_adapter = RSSFeedSource() if live else FakeFeedSource()
    try:
        search_adapter = resolve("news_search", (lambda: None) if live else FakeNewsSearch)
    except ValueError:  # a misconfigured app counts as not connected
        search_adapter = None
    since_dt = datetime.now(UTC) - timedelta(days=days)
    sources = _execute_list_sources(
        conn, workspace_id=workspace_id, user_id=user_id, include_shared=True
    )
    if search_adapter is not None and any(_is_search_source(s) for s in sources):
        # Already at the monthly cap: refuse the whole check (402) before any call (ADR-016).
        _execute_preflight_mcp_spend(
            conn, workspace_id=workspace_id, run_id=None, estimated_cost=Decimal(0)
        )
    deadline = time.monotonic() + CHECK_ALL_SECONDS
    rows: list[dict[str, Any]] = []
    for src in sources:
        row = _check_one_source(
            conn,
            src,
            workspace_id=workspace_id,
            expired=time.monotonic() >= deadline,
            since_dt=since_dt,
            adapters=(feed_adapter, search_adapter),
        )
        rows.append({"source_id": str(src["id"]), **row})
    return rows


def _is_search_source(src: dict[str, Any]) -> bool:
    return bool(src.get("enabled", True)) and src.get("fetch_mode") != "feed"


def _failed_source_row(src: dict[str, Any], message: str) -> dict[str, Any]:
    return {
        "name": str(src.get("name") or src.get("domain") or ""),
        "domain": str(src.get("domain") or ""),
        "fetch_mode": str(src.get("fetch_mode") or "site_search"),
        "enabled": True,
        "records_found": 0,
        "dated_records_count": 0,
        "dated_pct": 0.0,
        "status": "error",
        "error": message,
        "notes": src.get("notes"),
    }


def _paid_search_refusal(
    conn: psycopg.Connection[Any], workspace_id: uuid.UUID, adapter: Any
) -> str | None:
    """Why the next paid search call must not run, or None. Checked before every call."""
    unit = Decimal(str(getattr(getattr(adapter, "settings", None), "unit_cost_usd", 0)))
    if (
        unit > 0
        and _select_primary_campaign(db.list_campaigns(conn, workspace_id=workspace_id)) is None
    ):
        return "Set a monthly budget cap before checking search sources"
    try:
        _execute_preflight_mcp_spend(
            conn, workspace_id=workspace_id, run_id=None, estimated_cost=unit
        )
    except budget.MonthlyCapReached:
        return "Monthly budget cap reached"
    return None


def _check_one_source(  # noqa: PLR0913
    conn: psycopg.Connection[Any],
    src: dict[str, Any],
    *,
    workspace_id: uuid.UUID,
    expired: bool,
    since_dt: datetime,
    adapters: tuple[Any, Any],
) -> dict[str, Any]:
    feed_adapter, search_adapter = adapters
    if expired and src.get("enabled", True):
        return _failed_source_row(src, "Timed out; check again")
    if _is_search_source(src) and search_adapter is not None:
        refusal = _paid_search_refusal(conn, workspace_id, search_adapter)
        if refusal:
            return _failed_source_row(src, refusal)
    return _verify_single_source(src, since_dt, since_dt.date(), feed_adapter, search_adapter)


LLM_STAGES: tuple[str, ...] = ("research", "score", "brief", "write", "evaluate", "review")


def _unwrap_schema_prop(prop: dict[str, Any]) -> dict[str, Any]:
    """Unwrap nullable anyOf/oneOf JSON Schema property into its primary branch."""
    for union_key in ("anyOf", "oneOf"):
        branches = prop.get(union_key)
        if isinstance(branches, list):
            for branch in branches:
                if isinstance(branch, dict) and branch.get("type") != "null":
                    return {**prop, **branch}
    return prop


def _classify_field_widget(
    field_name: str,
    unwrapped: dict[str, Any],
    secrets: set[str],
) -> tuple[str, str, bool, list[Any] | None]:
    """Classify JSON schema property into (widget, field_type, is_secret, options)."""
    prop_type = str(unwrapped.get("type") or "string")
    enum_vals = unwrapped.get("enum")

    if field_name in secrets:
        return "password", "string", True, None
    if field_name == "models_by_stage":
        return "stage_models", "object", False, None
    if isinstance(enum_vals, list) and enum_vals:
        return "select", prop_type, False, list(enum_vals)
    if prop_type == "boolean":
        return "checkbox", "boolean", False, None
    if prop_type in ("integer", "number"):
        return "number", prop_type, False, None
    if prop_type == "object":
        return "json", "object", False, None
    if prop_type == "array":
        return "list", "array", False, None
    return "text", prop_type, False, None


def extract_settings_field_specs(settings_cls: type[BaseModel]) -> list[dict[str, Any]]:
    """Extract UI widget specifications from a plugin Settings Pydantic model JSON Schema."""
    schema = settings_cls.model_json_schema()
    properties: dict[str, Any] = schema.get("properties", {})
    required_set = set(schema.get("required", []))
    default_instance = settings_cls()
    secrets = secret_fields(settings_cls)

    specs: list[dict[str, Any]] = []
    for field_name, raw_prop in properties.items():
        unwrapped = _unwrap_schema_prop(raw_prop)
        widget, field_type, is_secret, options = _classify_field_widget(
            field_name, unwrapped, secrets
        )
        default_val = (
            None
            if is_secret
            else safe_http.visible_setting(getattr(default_instance, field_name, None))
        )
        specs.append(
            {
                "name": field_name,
                "title": str(raw_prop.get("title") or field_name),
                "widget": widget,
                "field_type": field_type,
                "is_secret": is_secret,
                "required": field_name in required_set,
                "default": default_val,
                "options": options,
            }
        )
    return specs


def list_port_plugins() -> dict[str, list[dict[str, Any]]]:
    """Return discovered plugins grouped by port with their field specifications (F05 AC1)."""
    discovered = discover_plugins()
    result: dict[str, list[dict[str, Any]]] = {p: [] for p in PORTS}
    for port in PORTS:
        for plugin_name, plugin_cls in sorted(discovered.get(port, {}).items()):
            settings_cls = getattr(plugin_cls, "Settings", None)
            specs = extract_settings_field_specs(settings_cls) if settings_cls else []
            result[port].append(
                {
                    "plugin": plugin_name,
                    "fields": specs,
                }
            )
    return result


_LOCAL_LLM_PLUGINS = frozenset({"ollama", "openai_compat"})


_HIDDEN_ADVICE = "enter the full address again, because 'hidden address' only stands for one"
_USER_PART_ADVICE = (
    "remove the user name and password from the address, and write another '@' as '%40'"
)


def _address_advice(clean: str, *, allow_local: bool) -> str | None:
    """Say how to correct an unsafe address; never repeat it, because it can hold a key."""
    advice = "use a public https address that resolves"
    if allow_local:
        advice = "use an http or https address; link-local and metadata hosts are forbidden"
    try:
        parts = urlsplit(clean)
    except ValueError:
        return advice
    try:
        _ = parts.port
    except ValueError:  # no number, as in `user:pa/ss@host`
        return "the port must be a number from 0 to 65535"
    if safe_http.visible_setting(clean) != clean:
        return _USER_PART_ADVICE
    try:
        if allow_local:
            from engine.integrations.openai_compat import validate_llm_base_url

            validate_llm_base_url(clean)
        else:
            safe_http.validate_safe_url(clean)
    except (ValueError, safe_http.SafeHTTPError):
        return advice
    return None


def _is_url_setting(key: str, value: Any) -> bool:
    if not isinstance(value, str) or not value.strip():
        return False
    return "url" in key.lower() or value.strip().lower().startswith(("http://", "https://"))


def _validate_integration_urls(
    settings_dict: dict[str, Any],
    *,
    allow_local: bool = False,
) -> None:
    """Validate URL-like settings against SSRF rules via safe_http (F05 AC7)."""
    for key, val in settings_dict.items():
        advice = None
        if '"hidden address"' in json.dumps(val, default=str, skipkeys=True):  # sent back
            advice = _HIDDEN_ADVICE
        elif _is_url_setting(key, val):
            advice = _address_advice(val.strip(), allow_local=allow_local)
        elif safe_http.visible_setting(val) != val:
            advice = _USER_PART_ADVICE
        if advice:
            msg = f"Unsafe URL in setting '{key}': {advice}"
            raise ValueError(msg)


def _resolve_integration_masked_secrets(
    row: dict[str, Any] | None,
    encryption_key: str | list[str] | None = None,
) -> dict[str, str]:
    """Return masked secret dictionary for an integration row without exposing raw values."""
    if row is None or not row.get("secrets"):
        return {}
    try:
        keys = _resolve_keys(encryption_key)
        decrypted = decrypt_secrets(row["secrets"], keys)
        return mask_secrets(decrypted)
    except Exception:
        return {}


def _format_integration_row(
    row: dict[str, Any],
    masked: dict[str, str],
) -> dict[str, Any]:
    """Format a workspace_integrations row with masked secrets and no raw bytea."""
    row, credentials = split_row(row)
    masked = {**mask_secrets(credentials), **masked}
    return {
        "workspace_id": row["workspace_id"],
        "port": str(row["port"]),
        "plugin": str(row["plugin"]),
        "settings": safe_http.visible_setting(dict(row.get("settings") or {})),
        "masked_secrets": masked,
        "key_version": int(row.get("key_version") or 1),
        "last_test_ok": row.get("last_test_ok"),
        "last_tested_at": row.get("last_tested_at"),
        "updated_by": row.get("updated_by"),
        "updated_at": row.get("updated_at"),
        "inherited_from": row.get("inherited_from"),
    }


def _audit_setting(key: str, value: Any) -> Any:
    """Show an address as scheme, host and port, and mask a sensitive value."""
    if isinstance(value, str | list | dict) and value and _is_sensitive_key(key):
        return "hidden"
    if isinstance(value, dict):
        return {name: _audit_setting(name, item) for name, item in value.items()}
    if isinstance(value, list):
        return [_audit_setting(key, item) for item in value]
    if _is_url_setting(key, value):
        return safe_http.origin_only(value.strip())
    return safe_http.visible_setting(value)


def _integration_snapshot(row: dict[str, Any], masked: dict[str, str]) -> dict[str, Any]:
    settings = dict(row.get("settings") or {})
    return {
        "port": str(row["port"]),
        "plugin": str(row["plugin"]),
        "settings": {key: _audit_setting(key, value) for key, value in settings.items()},
        "masked_secrets": dict(masked),
    }


def _changed_settings(before: dict[str, Any] | None, after: dict[str, Any]) -> list[str]:
    """Names of the settings that differ, so an edited address stays visible when masked."""
    old = dict((before or {}).get("settings") or {})
    new = dict(after.get("settings") or {})
    return sorted(key for key in old.keys() | new.keys() if old.get(key) != new.get(key))


def list_integrations(
    conn: psycopg.Connection[Any] | None = None,
    *,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
    encryption_key: str | list[str] | None = None,
) -> list[dict[str, Any]]:
    """List configured integrations for a workspace with masked secrets (F05 AC2)."""
    if conn is not None:
        return _execute_list_integrations(
            conn,
            workspace_id=workspace_id,
            user_id=user_id,
            encryption_key=encryption_key,
        )
    with db.get_connection() as managed_conn:
        return _execute_list_integrations(
            managed_conn,
            workspace_id=workspace_id,
            user_id=user_id,
            encryption_key=encryption_key,
        )


def _execute_list_integrations(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
    encryption_key: str | list[str] | None,
) -> list[dict[str, Any]]:
    require_member(conn, workspace_id=workspace_id, user_id=user_id)
    results: list[dict[str, Any]] = []
    for port in db.list_effective_integration_ports(conn, workspace_id=workspace_id):
        row = cast(
            "dict[str, Any]", effective_integration(conn, workspace_id=workspace_id, port=port)
        )
        masked = _resolve_integration_masked_secrets(row, encryption_key)
        formatted = _format_integration_row(row, masked)
        port_plugins = discover_plugins(formatted["port"]).get(formatted["port"], {})
        if _missing_required_secrets(port_plugins.get(formatted["plugin"]), masked):
            formatted["last_test_ok"] = False
        results.append(formatted)
    return results


def _missing_required_secrets(plugin_cls: type[Any] | None, masked: dict[str, str]) -> list[str]:
    """Secrets the plugin needs that the workspace has not stored (env fallbacks don't count)."""
    return [name for name in getattr(plugin_cls, "required_secrets", ()) if name not in masked]


def _merge_secret_inputs(
    raw_secrets: dict[str, Any],
    existing_secrets: dict[str, Any],
) -> dict[str, Any]:
    """Merge secret inputs over existing secrets: an empty text keeps a value, null clears it."""
    merged = dict(existing_secrets)
    for k, v in raw_secrets.items():
        if v is None:
            merged.pop(k, None)
        elif str(v).strip() != "":
            merged[k] = v
    return merged


def _merge_and_split_integration_inputs(
    plugin_cls: type[Any],
    raw_settings: dict[str, Any],
    raw_secrets: dict[str, Any],
    existing_secrets: dict[str, Any],
    *,
    allow_local: bool = False,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Validate combined plugin settings and split into non-secret settings and raw secrets."""
    raw_settings, credentials = split_credentials(raw_settings, secret_fields(plugin_cls.Settings))
    merged_secrets = checked_secrets(
        plugin_cls,
        _merge_secret_inputs(raw_secrets, _merge_secret_inputs(credentials, existing_secrets)),
    )
    untyped = untyped_credentials(plugin_cls)
    if untyped:
        msg = f"This plugin must type its credentials as SecretStr: {', '.join(sorted(untyped))}"
        raise ValueError(msg)
    validated = validate_settings(plugin_cls.Settings, {**raw_settings, **merged_secrets})
    json_safe_settings = validated.model_dump(mode="json")
    specs = {f["name"]: f for f in extract_settings_field_specs(plugin_cls.Settings)}

    clean_settings: dict[str, Any] = {}
    clean_secrets: dict[str, Any] = {}
    for field_name, spec in specs.items():
        val = getattr(validated, field_name, None)
        if spec["is_secret"]:
            raw_val = val.get_secret_value() if isinstance(val, SecretStr) else val
            if field_name in merged_secrets and raw_val is not None:
                clean_secrets[field_name] = raw_val
        else:
            clean_settings[field_name] = json_safe_settings.get(field_name, val)

    _validate_integration_urls(clean_settings, allow_local=allow_local)
    return clean_settings, clean_secrets


def save_integration(  # noqa: PLR0913
    conn: psycopg.Connection[Any] | None = None,
    *,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
    port: str,
    plugin: str,
    settings: dict[str, Any] | None = None,
    secrets: dict[str, Any] | None = None,
    encryption_key: str | None = None,
) -> dict[str, Any]:
    """Validate, encrypt secrets, and save a workspace integration (F05 AC1, AC2, AC5, AC7)."""
    payload: dict[str, Any] = {
        "workspace_id": workspace_id,
        "user_id": user_id,
        "port": port,
        "plugin": plugin,
        "settings": settings or {},
        "secrets": secrets or {},
        "encryption_key": encryption_key,
    }
    if conn is not None:
        return _execute_save_integration(conn, payload)
    with db.get_connection() as managed_conn:
        return _execute_save_integration(managed_conn, payload)


def _open_saved_secrets(
    saved: bytes, keys: list[str], *, plugin_cls: type[Any], params: dict[str, Any]
) -> dict[str, Any]:
    try:
        return decrypt_secrets(saved, keys)
    except InvalidToken:
        fields = secret_fields(plugin_cls.Settings)
        # The saved value does not say which fields it holds, so a save must set or clear them all.
        sent = [*split_credentials(params["settings"], fields)[1].items()]
        sent += params["secrets"].items()
        if fields <= {name for name, value in sent if value is None or str(value).strip()}:
            return {}
        msg = (
            "No current key opens the saved secrets. "
            f"Enter all secrets of this app again: {', '.join(sorted(fields))}."
        )
        raise ValueError(msg) from None


def _upsert_integration_inside_tx(
    conn: psycopg.Connection[Any],
    params: dict[str, Any],
) -> dict[str, Any]:
    workspace_id: uuid.UUID = params["workspace_id"]
    user_id: uuid.UUID = params["user_id"]
    port: str = params["port"]
    plugin: str = params["plugin"]
    encryption_key: str | None = params["encryption_key"]

    if port not in PORTS:
        msg = f"Invalid integration port '{port}'"
        raise ValueError(msg)
    if port == "llm_local" and plugin not in _LOCAL_LLM_PLUGINS:
        msg = f"The llm_local port takes only ollama or openai_compat, not '{plugin}'"
        raise ValueError(msg)
    plugin_cls = get_plugin(port, plugin)

    existing = db.get_workspace_integration(conn, workspace_id=workspace_id, port=port)
    existing_secrets: dict[str, Any] = {}
    if existing is not None:
        existing, credentials = split_row(existing)
        if existing.get("plugin") == plugin:
            existing_secrets = credentials
            if existing.get("secrets") is not None:
                keys = _resolve_keys(encryption_key)
                existing_secrets |= _open_saved_secrets(
                    existing["secrets"], keys, plugin_cls=plugin_cls, params=params
                )

    clean_settings, clean_secrets = _merge_and_split_integration_inputs(
        plugin_cls,
        params["settings"],
        params["secrets"],
        existing_secrets,
        allow_local=plugin in _LOCAL_LLM_PLUGINS,
    )
    if port == "llm_local":
        from engine.integrations.openai_compat import require_local_llm_url

        if Decimal(str(clean_settings["unit_cost_usd"])) > 0:
            msg = "A local AI app must be free: unit_cost_usd must be 0"
            raise ValueError(msg)
        require_local_llm_url(clean_settings["base_url"], free_local=clean_settings["free_local"])

    encrypted_bytes: bytes | None = None
    if clean_secrets:
        keys = _resolve_keys(encryption_key)
        encrypted_bytes = encrypt_secrets(clean_secrets, keys[0])

    masked_before = mask_secrets(existing_secrets) if existing is not None else {}
    masked_after = mask_secrets(clean_secrets)

    saved = db.upsert_workspace_integration(
        conn,
        workspace_id=workspace_id,
        port=port,
        plugin=plugin,
        settings=clean_settings,
        secrets=encrypted_bytes,
        updated_by=user_id,
    )
    entity_id = uuid.uuid5(workspace_id, f"integration:{port}")
    events.emit(
        conn,
        workspace_id=workspace_id,
        event_type="settings.changed",
        entity_type="integration",
        entity_id=entity_id,
        payload={
            "before": (
                _integration_snapshot(existing, masked_before) if existing is not None else None
            ),
            "after": _integration_snapshot(saved, masked_after),
            "settings_changed": _changed_settings(existing, saved),
        },
        actor_user_id=user_id,
    )
    return _format_integration_row(saved, masked_after)


def _execute_save_integration(
    conn: psycopg.Connection[Any],
    params: dict[str, Any],
) -> dict[str, Any]:
    _execute_require_role(
        conn,
        workspace_id=params["workspace_id"],
        user_id=params["user_id"],
        allowed_roles=("admin",),
        action="managing integrations",
    )
    with conn.transaction():
        return _upsert_integration_inside_tx(conn, params)


@_authorized
def set_integration_parent(  # noqa: PLR0913
    conn: psycopg.Connection[Any] | None = None,
    *,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
    parent_workspace_id: uuid.UUID,
    port: str | None = None,
    replace_own: bool = False,
) -> dict[str, list[str]]:
    """Link inheritable ports of a workspace to a parent workspace's apps (ADR-046)."""
    params: dict[str, Any] = {
        "workspace_id": workspace_id,
        "user_id": user_id,
        "parent_workspace_id": parent_workspace_id,
        "port": port,
        "replace_own": replace_own,
    }
    if conn is not None:
        return _execute_set_integration_parent(conn, params)
    with db.get_connection() as managed_conn:
        return _execute_set_integration_parent(managed_conn, params)


def _inherit_ports(
    conn: psycopg.Connection[Any], parent_workspace_id: uuid.UUID, port: str | None
) -> list[str]:
    if port is not None and port not in INHERITABLE_PORTS:
        msg = f"Port '{port}' cannot be inherited; it stays per workspace"
        raise ValueError(msg)
    parent_ports = [
        str(row["port"])
        for row in db.list_workspace_integrations(conn, workspace_id=parent_workspace_id)
        if row["port"] in INHERITABLE_PORTS
    ]
    if port is None and not parent_ports:
        msg = "The parent workspace has no app to inherit"
        raise ValueError(msg)
    if port is None:
        return parent_ports
    if port not in parent_ports:
        msg = f"The parent workspace has no '{port}' app to inherit"
        raise ValueError(msg)
    return [port]


def _execute_set_integration_parent(
    conn: psycopg.Connection[Any], params: dict[str, Any]
) -> dict[str, list[str]]:
    workspace_id: uuid.UUID = params["workspace_id"]
    parent_id: uuid.UUID = params["parent_workspace_id"]
    user_id: uuid.UUID = params["user_id"]
    if parent_id == workspace_id:
        msg = "A workspace cannot inherit apps from itself"
        raise ValueError(msg)
    _execute_require_role(
        conn,
        workspace_id=parent_id,
        user_id=user_id,
        allowed_roles=("admin",),
        action="sharing this workspace's integrations",
    )
    ports = _inherit_ports(conn, parent_id, params["port"])
    previous: dict[str, str | None] = {}
    with conn.transaction():
        # Re-points of one child run one at a time, so `previous` is the committed parent.
        db.get_workspace_config(conn, workspace_id=workspace_id, for_update=True)
        for port in ports:
            old = db.upsert_integration_link(
                conn,
                workspace_id=workspace_id,
                port=port,
                parent_workspace_id=parent_id,
                created_by=user_id,
            )
            previous[port] = str(old) if old is not None else None
        own = [
            str(row["port"])
            for row in db.list_workspace_integrations(conn, workspace_id=workspace_id)
            if row["port"] in ports
        ]
        replaced = own if params["replace_own"] else []
        db.delete_workspace_integrations(conn, workspace_id=workspace_id, ports=replaced)
        _emit_link_event(
            conn,
            workspace_id,
            user_id,
            {
                "parent_workspace_id": str(parent_id),
                "ports": ports,
                "replaced_own": replaced,
                "previous": previous,
            },
        )
        # The parent's audit log shows who lends its keys, and to which workspace.
        _emit_link_event(
            conn, parent_id, user_id, {"child_workspace_id": str(workspace_id), "ports": ports}
        )
        _tell_replaced_parents(conn, workspace_id, user_id, previous, parent_id)
    return {"ports": ports, "kept_own": [p for p in own if p not in replaced]}


@_authorized
def clear_integration_parent(
    conn: psycopg.Connection[Any] | None = None,
    *,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
    port: str | None = None,
) -> list[str]:
    """Remove parent links for one port or every port (ADR-046)."""
    if conn is not None:
        return _execute_clear_integration_parent(conn, workspace_id, user_id, port)
    with db.get_connection() as managed_conn:
        return _execute_clear_integration_parent(managed_conn, workspace_id, user_id, port)


def _execute_clear_integration_parent(
    conn: psycopg.Connection[Any], workspace_id: uuid.UUID, user_id: uuid.UUID, port: str | None
) -> list[str]:
    with conn.transaction():
        # Same lock as a re-point: the removed parents are the committed ones.
        db.get_workspace_config(conn, workspace_id=workspace_id, for_update=True)
        removed = db.delete_integration_links(conn, workspace_id=workspace_id, port=port)
        ports = [p for p, _ in removed]
        if not ports:
            return ports
        previous = {p: str(parent) for p, parent in removed}
        _emit_link_event(
            conn,
            workspace_id,
            user_id,
            {"parent_workspace_id": None, "ports": ports, "previous": previous},
        )
        for parent_id in {parent for _, parent in removed}:
            cleared = [p for p, parent in removed if parent == parent_id]
            _emit_cleared_link_event(conn, workspace_id, parent_id, user_id, cleared)
    return ports


def _emit_cleared_link_event(
    conn: psycopg.Connection[Any],
    child_id: uuid.UUID,
    parent_id: uuid.UUID,
    user_id: uuid.UUID,
    cleared: list[str],
) -> None:
    """Audit, in the parent's log, that it no longer lends these ports to the child."""
    _emit_link_event(
        conn,
        parent_id,
        user_id,
        {"child_workspace_id": str(child_id), "ports": [], "cleared": cleared},
    )


def _tell_replaced_parents(
    conn: psycopg.Connection[Any],
    child_id: uuid.UUID,
    user_id: uuid.UUID,
    previous: dict[str, str | None],
    new_parent_id: uuid.UUID,
) -> None:
    """Tell each earlier parent, other than the new one, that it lost the child's ports."""
    for old_id in {uuid.UUID(old) for old in previous.values() if old is not None}:
        if old_id != new_parent_id:
            cleared = [p for p, old in previous.items() if old == str(old_id)]
            _emit_cleared_link_event(conn, child_id, old_id, user_id, cleared)


def _emit_link_event(
    conn: psycopg.Connection[Any],
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
    payload: dict[str, Any],
) -> None:
    """Audit a link change; payloads hold ports and workspace ids, never secrets (ADR-046)."""
    events.emit(
        conn,
        workspace_id=workspace_id,
        event_type="settings.changed",
        entity_type="integration_link",
        entity_id=uuid.uuid5(workspace_id, "integration_link"),
        payload=payload,
        actor_user_id=user_id,
    )


def list_integration_presets() -> list[dict[str, Any]]:
    """Return all predefined integration stack presets (ADR-031)."""
    from engine.integrations.presets import list_presets

    return list_presets()


def apply_integration_preset(  # noqa: PLR0913
    conn: psycopg.Connection[Any] | None = None,
    *,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
    preset_name: str,
    port_overrides: dict[str, dict[str, Any]] | None = None,
    encryption_key: str | None = None,
) -> list[dict[str, Any]]:
    """Atomically apply a stack preset across all its ports and emit integration.preset_applied."""
    payload: dict[str, Any] = {
        "workspace_id": workspace_id,
        "user_id": user_id,
        "preset_name": preset_name,
        "port_overrides": port_overrides or {},
        "encryption_key": encryption_key,
    }
    if conn is not None:
        return _execute_apply_integration_preset(conn, payload)
    with db.get_connection() as managed_conn:
        return _execute_apply_integration_preset(managed_conn, payload)


def _execute_apply_integration_preset(
    conn: psycopg.Connection[Any],
    params: dict[str, Any],
) -> list[dict[str, Any]]:
    from engine.integrations.presets import get_preset

    workspace_id: uuid.UUID = params["workspace_id"]
    user_id: uuid.UUID = params["user_id"]
    _execute_require_role(
        conn,
        workspace_id=workspace_id,
        user_id=user_id,
        allowed_roles=("admin",),
        action="applying integration presets",
    )
    preset = get_preset(str(params["preset_name"]))
    overrides: dict[str, dict[str, Any]] = params["port_overrides"]

    results: list[dict[str, Any]] = []
    with conn.transaction():
        # A key rotation locks the rows in this order too.
        for port, plugin in sorted(preset["ports"].items()):
            override = overrides.get(port, {})
            results.append(
                _upsert_integration_inside_tx(
                    conn,
                    {
                        "workspace_id": workspace_id,
                        "user_id": user_id,
                        "port": port,
                        "plugin": plugin,
                        "settings": override.get("settings") or {},
                        "secrets": override.get("secrets") or {},
                        "encryption_key": params["encryption_key"],
                    },
                )
            )
        events.emit(
            conn,
            workspace_id=workspace_id,
            event_type="integration.preset_applied",
            entity_type="workspace",
            entity_id=workspace_id,
            payload={"preset": preset["name"], "ports": preset["ports"]},
            actor_user_id=user_id,
        )
    return results


def test_integration(
    conn: psycopg.Connection[Any] | None = None,
    *,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
    port: str,
    encryption_key: str | list[str] | None = None,
) -> dict[str, Any]:
    """Execute plugin healthcheck() and record last_test_ok / last_tested_at (F05 AC3, AC7)."""
    if conn is not None:
        return _execute_test_integration(
            conn,
            workspace_id=workspace_id,
            user_id=user_id,
            port=port,
            encryption_key=encryption_key,
        )
    with db.get_connection() as managed_conn:
        return _execute_test_integration(
            managed_conn,
            workspace_id=workspace_id,
            user_id=user_id,
            port=port,
            encryption_key=encryption_key,
        )


def _execute_test_integration(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
    port: str,
    encryption_key: str | list[str] | None,
) -> dict[str, Any]:
    _execute_require_role(
        conn,
        workspace_id=workspace_id,
        user_id=user_id,
        allowed_roles=("admin",),
        action="testing integrations",
    )
    now = datetime.now(UTC)
    try:
        plugin_cls, settings_instance = plugin_config(
            conn,
            workspace_id=workspace_id,
            port=port,
            encryption_key=encryption_key,
        )
    except IntegrationMisconfigured:
        _record_test_status(conn, workspace_id=workspace_id, port=port, ok=False, at=now)
        raise
    row = cast("dict[str, Any]", effective_integration(conn, workspace_id=workspace_id, port=port))
    masked = _resolve_integration_masked_secrets(row, encryption_key)
    try:
        missing = _missing_required_secrets(plugin_cls, masked)
        if missing:
            msg = f"Needs key: {', '.join(missing)}"
            raise ValueError(msg)
        _validate_integration_urls(
            settings_instance.model_dump(), allow_local=str(row["plugin"]) in _LOCAL_LLM_PLUGINS
        )  # same rule as save; the adapter's healthcheck then applies the cost rule (#151)
        adapter = plugin_cls(settings=settings_instance)
        adapter.healthcheck()
    except Exception as exc:
        _record_test_status(conn, workspace_id=workspace_id, port=port, ok=False, at=now)
        raise ValueError(str(exc)) from exc

    _record_test_status(conn, workspace_id=workspace_id, port=port, ok=True, at=now)
    return {
        "ok": True,
        "port": port,
        "plugin": str(row["plugin"]),
        "last_test_ok": True,
        "last_tested_at": now,
    }


def _record_test_status(
    conn: psycopg.Connection[Any], *, workspace_id: uuid.UUID, port: str, ok: bool, at: datetime
) -> None:
    """Store the result on the own row, or on the parent link for an inherited app (ADR-046)."""
    own = db.update_workspace_integration_test_status(
        conn, workspace_id=workspace_id, port=port, last_test_ok=ok, last_tested_at=at
    )
    if own is None:
        db.update_integration_link_test_status(
            conn, workspace_id=workspace_id, port=port, last_test_ok=ok, last_tested_at=at
        )


@_authorized
def run_now(  # noqa: PLR0913
    conn: psycopg.Connection[Any] | None = None,
    *,
    workspace_id: uuid.UUID,
    campaign_id: uuid.UUID,
    user_id: uuid.UUID,
    candidate_themes_count: int | None = None,
    research_depth: str | None = None,
    window_days: int = 7,
) -> uuid.UUID:
    """Trigger manual 'Run now' creating a queued run row with optional overrides (F18 AC2)."""
    from engine import scheduler

    override_snapshot = _validate_run_overrides(
        candidate_themes_count=candidate_themes_count, research_depth=research_depth
    )
    if type(window_days) is not int or not 1 <= window_days <= 30:
        msg = "window_days must be an integer between 1 and 30"
        raise ValueError(msg)

    def _exec(c: psycopg.Connection[Any]) -> uuid.UUID:
        _execute_require_role(
            c,
            workspace_id=workspace_id,
            user_id=user_id,
            allowed_roles=("admin", "editor"),
            action="triggering campaign runs",
        )
        run_id = scheduler.trigger_campaign_run(
            c,
            workspace_id=workspace_id,
            campaign_id=campaign_id,
            trigger="manual",
            window_days=window_days,
            created_by=user_id,
        )
        # The worker reads this snapshot when it runs research, scoring and briefs.
        if override_snapshot:
            events.emit(
                c,
                workspace_id=workspace_id,
                event_type="run.config_snapshot",
                entity_type="run",
                entity_id=run_id,
                payload=override_snapshot,
                actor_user_id=user_id,
            )
        return run_id

    if conn is not None:
        return _exec(conn)
    with db.get_connection() as new_conn:
        return _exec(new_conn)


def list_runs(
    conn: psycopg.Connection[Any] | None = None,
    *,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
    campaign_id: uuid.UUID | None = None,
) -> list[dict[str, Any]]:
    """List runs for a workspace visible to member."""
    if conn is not None:
        require_member(conn, workspace_id=workspace_id, user_id=user_id)
        return db.list_runs(conn, workspace_id=workspace_id, campaign_id=campaign_id)

    with db.get_connection() as new_conn:
        require_member(new_conn, workspace_id=workspace_id, user_id=user_id)
        return db.list_runs(new_conn, workspace_id=workspace_id, campaign_id=campaign_id)


@_authorized
def execute_run_pipeline(
    conn: psycopg.Connection[Any] | None = None,
    *,
    workspace_id: uuid.UUID,
    run_id: uuid.UUID,
    user_id: uuid.UUID,
    offline: bool | None = None,
) -> dict[str, Any]:
    """Execute stages for a run."""
    from engine import pipeline

    if conn is not None:
        require_member(conn, workspace_id=workspace_id, user_id=user_id)
        return pipeline.execute_run(conn, run_id, workspace_id=workspace_id, offline=offline)

    with db.get_connection() as new_conn:
        require_member(new_conn, workspace_id=workspace_id, user_id=user_id)
        return pipeline.execute_run(new_conn, run_id, workspace_id=workspace_id, offline=offline)


def get_run(
    conn: psycopg.Connection[Any] | None = None,
    *,
    workspace_id: uuid.UUID,
    run_id: uuid.UUID,
    user_id: uuid.UUID,
) -> dict[str, Any] | None:
    """Retrieve run details for a member (F18)."""
    if conn is not None:
        require_member(conn, workspace_id=workspace_id, user_id=user_id)
        return db.get_run(conn, workspace_id=workspace_id, run_id=run_id)
    with db.get_connection() as new_conn:
        require_member(new_conn, workspace_id=workspace_id, user_id=user_id)
        return db.get_run(new_conn, workspace_id=workspace_id, run_id=run_id)


def resolve_workspace(
    conn: psycopg.Connection[Any] | None = None,
    *,
    workspace_identifier: str | None = None,
) -> dict[str, Any]:
    """Resolve a workspace by UUID or slug (or first workspace if omitted)."""

    def _resolve(c: psycopg.Connection[Any]) -> dict[str, Any]:
        ws = None
        if not workspace_identifier:
            all_ws = db.list_workspaces(c)
            if not all_ws:
                msg = "No workspaces found"
                raise ValueError(msg)
            ws = all_ws[0]
        else:
            try:
                ws_id = uuid.UUID(workspace_identifier)
                ws = db.get_workspace(c, workspace_id=ws_id)
            except ValueError:
                ws = db.get_workspace_by_slug(c, slug=workspace_identifier)

        if not ws:
            msg = f"Workspace '{workspace_identifier}' not found"
            raise ValueError(msg)

        ws_id = uuid.UUID(str(ws["workspace_id"]))
        owner = db.get_workspace_owner(c, workspace_id=ws_id)
        owner_id = uuid.UUID(str(owner["user_id"])) if owner else None
        res = dict(ws)
        res["owner_user_id"] = owner_id
        return res

    if conn is not None:
        return _resolve(conn)
    with db.get_connection() as managed_conn:
        return _resolve(managed_conn)


def _find_campaign(
    campaigns: list[dict[str, Any]], campaign_identifier: str | None
) -> dict[str, Any] | None:
    if campaign_identifier is None:
        return campaigns[0] if campaigns else None

    try:
        c_id = uuid.UUID(campaign_identifier)
        for camp in campaigns:
            if camp["id"] == c_id:
                return camp
    except ValueError:
        pass

    for camp in campaigns:
        if camp.get("name") == campaign_identifier:
            return camp

    return None


def resolve_campaign(
    conn: psycopg.Connection[Any] | None = None,
    *,
    workspace_id: uuid.UUID,
    campaign_identifier: str | None = None,
) -> dict[str, Any]:
    """Resolve a campaign by UUID or name within a workspace, defaulting to the first campaign."""

    def _resolve(c: psycopg.Connection[Any]) -> dict[str, Any]:
        campaigns = db.list_campaigns(c, workspace_id=workspace_id)
        if not campaigns:
            msg = f"No campaigns found for workspace {workspace_id}"
            raise ValueError(msg)

        found = _find_campaign(campaigns, campaign_identifier)
        if found is not None:
            return found

        msg = f"Campaign '{campaign_identifier}' not found in workspace {workspace_id}"
        raise ValueError(msg)

    if conn is not None:
        return _resolve(conn)
    with db.get_connection() as managed_conn:
        return _resolve(managed_conn)


def _validate_run_overrides(
    *,
    candidate_themes_count: int | None,
    research_depth: str | None,
) -> dict[str, Any]:
    snapshot: dict[str, Any] = {}
    if candidate_themes_count is not None:
        if (
            isinstance(candidate_themes_count, bool)
            or not isinstance(candidate_themes_count, int)
            or not (5 <= candidate_themes_count <= 30)
        ):
            msg = "candidate_themes_count must be an integer between 5 and 30"
            raise ValueError(msg)
        snapshot["candidate_themes_count"] = candidate_themes_count
    if research_depth is not None:
        from engine.contracts import resolve_research_profile

        snapshot["research_depth"] = resolve_research_profile(research_depth).depth
    return snapshot


def run_week(  # noqa: PLR0913
    conn: psycopg.Connection[Any] | None = None,
    *,
    workspace_identifier: str,
    campaign_identifier: str | None = None,
    user_id: uuid.UUID | None = None,
    offline: bool = False,
    window_days: int = 7,
    candidate_themes_count: int | None = None,
    research_depth: str | None = None,
) -> dict[str, Any]:
    """Trigger and execute a weekly run for a campaign (F18 AC1-AC2)."""
    from engine import pipeline, scheduler

    override_snapshot = _validate_run_overrides(
        candidate_themes_count=candidate_themes_count,
        research_depth=research_depth,
    )

    def _exec(c: psycopg.Connection[Any]) -> dict[str, Any]:
        ws = resolve_workspace(c, workspace_identifier=workspace_identifier)
        ws_id = uuid.UUID(str(ws["workspace_id"]))
        actor_id = user_id or ws.get("owner_user_id")
        if not actor_id:
            msg = f"No user or owner found for workspace '{workspace_identifier}'"
            raise ValueError(msg)

        camp = resolve_campaign(c, workspace_id=ws_id, campaign_identifier=campaign_identifier)
        camp_id = uuid.UUID(str(camp["id"]))

        run_id = scheduler.trigger_campaign_run(
            c,
            workspace_id=ws_id,
            campaign_id=camp_id,
            trigger="manual",
            window_days=window_days,
            created_by=actor_id,
        )
        if override_snapshot:
            events.emit(
                c,
                workspace_id=ws_id,
                event_type="run.config_snapshot",
                entity_type="run",
                entity_id=run_id,
                payload=override_snapshot,
                actor_user_id=actor_id,
            )

        adapters: dict[str, Any] = {}
        if offline:
            from engine.integrations.fakes import (
                FakeExtractor,
                FakeFeedSource,
                FakeLLM,
                FakeNewsSearch,
            )

            adapters = {
                "feed_adapter": FakeFeedSource(),
                "news_search_adapter": FakeNewsSearch(),
                "extractor_adapter": FakeExtractor(),
                "llm_adapter": FakeLLM(),
            }

        result_run = pipeline.execute_run(
            c,
            run_id,
            workspace_id=ws_id,
            offline=offline,
            **adapters,
        )
        if result_run.get("status") == "completed":
            report(c, workspace_id=ws_id, run_id=run_id)
        return result_run

    if conn is not None:
        return _exec(conn)
    with db.get_connection() as managed_conn:
        return _exec(managed_conn)


def _run_stage_research_record(
    c: psycopg.Connection[Any],
    *,
    rec_ws: uuid.UUID,
    target_id: uuid.UUID,
    offline: bool,
) -> dict[str, Any]:
    from engine import research

    adapters: dict[str, Any] = {}
    if offline:
        from engine.integrations.fakes import FakeExtractor, FakeLLM

        adapters = {"extractor_adapter": FakeExtractor(), "llm_adapter": FakeLLM()}
    re_run_rec = research.re_run_failed_record(
        c,
        workspace_id=rec_ws,
        record_id=target_id,
        **adapters,
    )
    return {"record": re_run_rec, "type": "research_record"}


def _run_stage_pipeline_run(  # noqa: PLR0913
    c: psycopg.Connection[Any],
    *,
    run_ws: uuid.UUID,
    target_id: uuid.UUID,
    run_row: dict[str, Any],
    stage: str | None,
    offline: bool | None,
) -> dict[str, Any]:
    from engine import pipeline

    target_stage = stage or str(run_row.get("stage") or "research")
    adapters_pipeline: dict[str, Any] = {}
    if offline:
        from engine.integrations.fakes import (
            FakeExtractor,
            FakeFeedSource,
            FakeLLM,
            FakeNewsSearch,
        )

        adapters_pipeline = {
            "feed_adapter": FakeFeedSource(),
            "news_search_adapter": FakeNewsSearch(),
            "extractor_adapter": FakeExtractor(),
            "llm_adapter": FakeLLM(),
        }

    re_run_items = pipeline.re_run_failed_stage_items(
        c,
        workspace_id=run_ws,
        run_id=target_id,
        stage=target_stage,
        offline=offline,
        extractor_adapter=adapters_pipeline.get("extractor_adapter"),
        llm_adapter=adapters_pipeline.get("llm_adapter"),
    )

    if run_row.get("status") in ("blocked", "failed", "queued"):
        result_run = pipeline.execute_run(
            c,
            target_id,
            workspace_id=run_ws,
            offline=offline,
            **adapters_pipeline,
        )
    else:
        result_run = db.get_run(c, workspace_id=run_ws, run_id=target_id) or run_row

    return {
        "run": result_run,
        "re_run_items_count": len(re_run_items),
        "type": "run",
    }


def run_stage(
    conn: psycopg.Connection[Any] | None = None,
    *,
    stage_or_record_id: str | uuid.UUID,
    stage: str | None = None,
    offline: bool = False,
) -> dict[str, Any]:
    """Re-run a failed record or re-run/resume a stage in a run (F18 AC3, AC4)."""

    def _exec(c: psycopg.Connection[Any]) -> dict[str, Any]:
        target_id = (
            uuid.UUID(stage_or_record_id)
            if isinstance(stage_or_record_id, str)
            else stage_or_record_id
        )

        rec_ws = db.get_research_record_workspace_id(c, record_id=target_id)
        if rec_ws is not None:
            return _run_stage_research_record(
                c, rec_ws=rec_ws, target_id=target_id, offline=offline
            )

        run_ws = db.get_run_workspace_id(c, run_id=target_id)
        if run_ws is None:
            msg = f"No run or research record found with ID '{stage_or_record_id}'"
            raise ValueError(msg)

        run_row = db.get_run(c, workspace_id=run_ws, run_id=target_id)
        if not run_row:
            msg = f"Run '{target_id}' not found"
            raise ValueError(msg)

        return _run_stage_pipeline_run(
            c,
            run_ws=run_ws,
            target_id=target_id,
            run_row=run_row,
            stage=stage,
            offline=offline,
        )

    if conn is not None:
        return _exec(conn)
    with db.get_connection() as managed_conn:
        return _exec(managed_conn)


def _refuse_unsafe_rerun(
    c: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    run_id: uuid.UUID,
    run_row: dict[str, Any],
) -> None:
    """Refuse a re-run that could undo Gate 1 decisions or spend past the run cap."""
    status = run_row.get("status")
    if status not in ("failed", "blocked"):
        msg = "Only a failed or blocked run can be re-run"
        raise ValueError(msg)
    runs = db.list_runs(
        c, workspace_id=workspace_id, campaign_id=uuid.UUID(str(run_row["campaign_id"]))
    )
    # A newer queued or running run is left to the claim, which answers 409.
    latest = _newest_run([r for r in runs if r["status"] not in ("queued", "running")])
    if latest is not None and str(latest["id"]) != str(run_id):
        if run_row["code_version"] == _ADHOC_RUN_VERSION != latest["code_version"]:
            msg = (
                "This run was made by an import or ingest, and the campaign has a weekly run, "
                "so it cannot be re-run; start a new run instead"
            )
            raise ValueError(msg)
        msg = "Only the campaign's latest run can be re-run; start a new run instead"
        raise ValueError(msg)
    if any(
        o["status"] != "scored"
        for o in db.list_opportunities(c, workspace_id=workspace_id, run_id=run_id)
    ):
        msg = "This run has ideas already decided at Gate 1; start a new run instead"
        raise ValueError(msg)
    if status == "blocked" and run_row.get("blocked_reason") == "cap_reached":
        # Same rule as budget.resume_run_budget: resume only strictly below the cap.
        run_cap = Decimal(str(run_row["run_cap_usd"]))
        spent = db.get_run_total_cost(c, workspace_id=workspace_id, run_id=run_id)
        if spent >= run_cap:
            raise budget.BudgetCapReached(run_id, run_cap, spent)


RERUN_STAGES = ("research", "score")


@_authorized
def rerun_stage(
    conn: psycopg.Connection[Any] | None = None,
    *,
    workspace_id: uuid.UUID,
    run_id: uuid.UUID,
    user_id: uuid.UUID,
    stage: str,
) -> dict[str, Any]:
    """Re-run one stage of a failed or blocked run, within the campaign caps (F18 AC3, M18-06)."""
    if stage not in RERUN_STAGES:
        msg = f"stage must be one of: {', '.join(RERUN_STAGES)}"
        raise ValueError(msg)

    def _exec(c: psycopg.Connection[Any]) -> dict[str, Any]:
        run_row = db.get_run(c, workspace_id=workspace_id, run_id=run_id)
        if run_row is None:
            msg = f"Run {run_id} not found"
            raise ValueError(msg)
        _refuse_unsafe_rerun(c, workspace_id=workspace_id, run_id=run_id, run_row=run_row)
        campaign = db.get_campaign(
            c, workspace_id=workspace_id, campaign_id=uuid.UUID(str(run_row["campaign_id"]))
        )
        if campaign is not None:
            budget.check_monthly_budget(
                c,
                workspace_id=workspace_id,
                monthly_cap_usd=Decimal(str(campaign["monthly_cap_usd"])),
            )
        budget.check_run_budget(
            c,
            workspace_id=workspace_id,
            run_id=run_id,
            run_cap_usd=Decimal(str(run_row["run_cap_usd"])),
        )
        from engine import pipeline

        # Claim before any paid work: a second click that read the same row loses here,
        # and runs_one_active refuses while another run of the campaign is active.
        try:
            claimed = db.update_run_status(
                c,
                workspace_id=workspace_id,
                run_id=run_id,
                expected_status=str(run_row["status"]),
                new_status="running",
                stage=stage,
                error={},
            )
        except psycopg.errors.UniqueViolation as exc:
            raise pipeline.ActiveRunExistsError(
                "Another run of this campaign is queued or running"
            ) from exc
        if not claimed:
            raise pipeline.ActiveRunExistsError("This run is already being re-run")
        events.emit(
            c,
            workspace_id=workspace_id,
            event_type="run.stage_rerun",
            entity_type="run",
            entity_id=run_id,
            payload={"stage": stage},
            actor_user_id=user_id,
        )
        # ponytail: runs inside the request, like `macy run-stage`; hand it to the worker
        # queue if a stage gets slow enough to time out the browser.
        return {
            "run": pipeline.execute_run(c, run_id, workspace_id=workspace_id, from_stage=stage),
            "type": "run",
        }

    if conn is not None:
        return _exec(conn)
    with db.get_connection() as managed_conn:
        return _exec(managed_conn)


def generate_crontab(
    conn: psycopg.Connection[Any] | None = None,
    *,
    workspace_id: uuid.UUID | None = None,
) -> str:
    """Generate Supercronic crontab for scheduled runs (F18 AC1)."""
    from engine import scheduler

    if conn is not None:
        return scheduler.generate_crontab(conn, workspace_id=workspace_id)
    with db.get_connection() as managed_conn:
        return scheduler.generate_crontab(managed_conn, workspace_id=workspace_id)


def trigger_scheduled_runs(
    conn: psycopg.Connection[Any] | None = None,
    *,
    workspace_id: uuid.UUID | None = None,
) -> list[uuid.UUID]:
    """Trigger any scheduled runs for active campaigns (F18 AC1)."""
    from engine import scheduler

    if conn is not None:
        return scheduler.trigger_due_scheduled_runs(conn, workspace_id=workspace_id)
    with db.get_connection() as managed_conn:
        return scheduler.trigger_due_scheduled_runs(managed_conn, workspace_id=workspace_id)


def score_run(
    conn: psycopg.Connection[Any] | None = None,
    *,
    workspace_id: uuid.UUID,
    run_id: uuid.UUID,
    offline: bool = False,
) -> list[dict[str, Any]]:
    """Score verified research records for a run (F09 AC1)."""

    def _exec(c: psycopg.Connection[Any]) -> list[dict[str, Any]]:
        from engine.strategy import score

        run_row = db.get_run(c, workspace_id=workspace_id, run_id=run_id)
        if not run_row:
            msg = f"Run {run_id} not found"
            raise ValueError(msg)
        llm_adapter = None
        if offline:
            from engine.integrations.fakes import FakeLLM

            llm_adapter = FakeLLM()
        return score.score_run(c, run_row, llm_adapter=llm_adapter)

    if conn is not None:
        return _exec(conn)
    with db.get_connection() as managed_conn:
        return _exec(managed_conn)


def _format_report_item(
    item: dict[str, Any],
    idx: int,
    is_recommended: bool,
    *,
    already_covered: bool = False,
    attachments: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Format single opportunity row into report item contract (F09 AC3, AC4, F10 AC5)."""
    payload = item.get("record_payload") or {}
    headline = payload.get("headline") or item.get("document_title") or "Opportunity"
    summary = payload.get("summary") or ""
    date_status = str(item.get("date_status") or "unverified").lower()
    pub_at = item.get("published_at")
    extra = attachments or {}

    return {
        "id": item["id"],
        "rank": item.get("rank") or (idx + 1),
        "title": headline,
        "summary": summary,
        "angle": item.get("angle", ""),
        "funnel_stage": item.get("funnel_stage", "mofu"),
        "confidence": item.get("confidence", "medium"),
        "total": float(item.get("total") or 0.0),
        "scores": item.get("scores") or {},
        "original_url": item.get("original_url", ""),
        "published_at": pub_at,
        "date_status": date_status,
        "is_verified_date": date_status == "verified",
        "is_recommended": is_recommended,
        "already_covered": already_covered,
        "status": item.get("status", "scored"),
        "decision_note": item.get("decision_note"),
        "decided_by": item.get("decided_by"),
        "decided_at": item.get("decided_at"),
        "is_rejected_story": bool(item.get("is_rejected_story")),
        "latest_brief": extra.get("latest_brief"),
        "latest_draft": extra.get("latest_draft"),
    }


def _emit_awaiting_approval_if_needed(  # noqa: PLR0913
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    run_id: uuid.UUID,
    camp_id: uuid.UUID | None,
    items: list[dict[str, Any]],
    creator_id: uuid.UUID | None,
) -> None:
    """Emit topics.awaiting_approval event idempotently if opportunities exist (F09 AC5)."""
    if not items:
        return
    existing = db.list_events(
        conn,
        workspace_id=workspace_id,
        event_type="topics.awaiting_approval",
        entity_id=run_id,
    )
    if existing:
        return
    rec_ids = [str(it["id"]) for it in items if it["is_recommended"]]
    events.emit(
        conn,
        workspace_id=workspace_id,
        event_type="topics.awaiting_approval",
        entity_type="run",
        entity_id=run_id,
        payload={
            "run_id": str(run_id),
            "campaign_id": str(camp_id) if camp_id else None,
            "recommended_count": len(rec_ids),
            "total_opportunities": len(items),
            "top_opportunity_ids": rec_ids,
        },
        actor_user_id=creator_id,
    )


def _build_report_items_for_run(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    run_id: uuid.UUID,
    raw_items: list[dict[str, Any]],
    articles_per_week: int,
) -> tuple[list[dict[str, Any]], int]:
    """Format ranked report items and compute recommendation eligibility."""
    rec_cap = max(3, articles_per_week)
    latest_briefs = db.list_latest_briefs_for_run(conn, workspace_id=workspace_id, run_id=run_id)
    latest_drafts = db.list_latest_drafts_for_run(conn, workspace_id=workspace_id, run_id=run_id)
    items: list[dict[str, Any]] = []
    rec_count = 0
    for idx, it in enumerate(raw_items):
        payload = it.get("record_payload") or {}
        headline = payload.get("headline") or it.get("document_title") or ""
        similar_pub = db.find_similar_publication(conn, workspace_id=workspace_id, title=headline)
        is_covered = similar_pub is not None
        is_rejected = bool(it.get("is_rejected_story")) or it.get("status") == "rejected"
        is_eligible = not is_rejected and not is_covered and it.get("status") == "scored"
        is_rec = is_eligible and rec_count < rec_cap
        if is_rec:
            rec_count += 1
        opp_uuid = uuid.UUID(str(it["id"]))
        items.append(
            _format_report_item(
                it,
                idx,
                is_rec,
                already_covered=is_covered,
                attachments={
                    "latest_brief": latest_briefs.get(opp_uuid),
                    "latest_draft": latest_drafts.get(opp_uuid),
                },
            )
        )
    return items, rec_count


def _resolve_report_run_meta(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    run_id: uuid.UUID,
    camp_row: dict[str, Any] | None,
) -> dict[str, Any]:
    camp_cfg = dict(camp_row.get("config") or {}) if camp_row else {}
    snap = db.get_latest_run_event_payload(
        conn, workspace_id=workspace_id, run_id=run_id, event_type="run.config_snapshot"
    )
    if snap:
        camp_cfg.update(snap)
    try:
        validated = CampaignConfig.model_validate(camp_cfg)
    except Exception:
        validated = CampaignConfig()

    summary = db.get_latest_run_event_payload(
        conn, workspace_id=workspace_id, run_id=run_id, event_type="run.discovery_summary"
    )
    return {
        "target_themes_count": int(
            (summary or {}).get("target_themes_count", validated.candidate_themes_count)
        ),
        "research_depth": str((summary or {}).get("research_depth", validated.research_depth)),
        "effective_window_days": (summary or {}).get("effective_window_days"),
        "auto_widened": bool((summary or {}).get("auto_widened", False)),
        "partial_shortlist": bool((summary or {}).get("partial_shortlist", False)),
    }


def _execute_report(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    run_id: uuid.UUID,
) -> dict[str, Any]:
    """Execute weekly report query, recommendation capping, and event emission."""
    run_row = db.get_run(conn, workspace_id=workspace_id, run_id=run_id)
    if not run_row:
        msg = f"Run {run_id} not found"
        raise ValueError(msg)

    camp_id = run_row.get("campaign_id")
    camp_row = (
        db.get_campaign(conn, workspace_id=workspace_id, campaign_id=camp_id) if camp_id else None
    )
    camp_name = camp_row.get("name", "Campaign") if camp_row else "Campaign"
    articles_per_week = int(camp_row.get("articles_per_week", 1)) if camp_row else 1
    run_meta = _resolve_report_run_meta(
        conn, workspace_id=workspace_id, run_id=run_id, camp_row=camp_row
    )
    target_limit = max(5, min(30, run_meta["target_themes_count"]))

    raw_items = db.get_opportunity_report_items(
        conn, workspace_id=workspace_id, run_id=run_id, limit=target_limit
    )
    items, rec_count = _build_report_items_for_run(
        conn,
        workspace_id=workspace_id,
        run_id=run_id,
        raw_items=raw_items,
        articles_per_week=articles_per_week,
    )

    _emit_awaiting_approval_if_needed(
        conn,
        workspace_id=workspace_id,
        run_id=run_id,
        camp_id=camp_id,
        items=items,
        creator_id=run_row.get("created_by"),
    )

    return {
        "run_id": run_id,
        "workspace_id": workspace_id,
        "campaign_id": camp_id,
        "campaign_name": camp_name,
        "articles_per_week": articles_per_week,
        "recommended_count": rec_count,
        "total_count": len(items),
        "target_themes_count": target_limit,
        "research_depth": run_meta["research_depth"],
        "effective_window_days": run_meta["effective_window_days"],
        "auto_widened": run_meta["auto_widened"],
        "partial_shortlist": run_meta["partial_shortlist"],
        "items": items,
    }


def report(
    conn: psycopg.Connection[Any] | None = None,
    *,
    workspace_id: uuid.UUID,
    run_id: uuid.UUID,
) -> dict[str, Any]:
    """Compile weekly opportunity report with recommendation capping and event emission (F09)."""
    if conn is not None:
        return _execute_report(conn, workspace_id=workspace_id, run_id=run_id)
    with db.get_connection() as managed_conn:
        return _execute_report(managed_conn, workspace_id=workspace_id, run_id=run_id)


def _normalize_decision_value(
    decision: str,
    *,
    positive: tuple[str, ...],
    positive_target: str,
    negative: tuple[str, ...],
    negative_target: str,
) -> str:
    """Normalize gate decision string to canonical target values."""
    norm = decision.strip().lower()
    if norm in positive:
        return positive_target
    if norm in negative:
        return negative_target
    msg = f"Invalid decision: '{decision}', expected '{positive_target}' or '{negative_target}'"
    raise ValueError(msg)


def _normalize_topic_decision(decision: str) -> str:
    """Normalize and validate topic decision string."""
    return _normalize_decision_value(
        decision,
        positive=("approve", "approved"),
        positive_target="approved",
        negative=("reject", "rejected"),
        negative_target="rejected",
    )


def _normalize_draft_decision(decision: str) -> str:
    """Normalize and validate Gate 2 draft decision string."""
    return _normalize_decision_value(
        decision,
        positive=("approve", "approved"),
        positive_target="approved",
        negative=("decline", "declined"),
        negative_target="declined",
    )


def _validate_topic_approver(  # noqa: PLR0913
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
    campaign_id: uuid.UUID,
) -> dict[str, Any]:
    """Verify approver role and creator lock unless team-collab is enabled (ADR-013, ADR-037)."""
    raw_role = require_member(conn, workspace_id=workspace_id, user_id=user_id)
    norm_role = normalize_workspace_role(raw_role)

    campaign = db.get_campaign(conn, workspace_id=workspace_id, campaign_id=campaign_id)
    if not campaign:
        msg = f"Campaign {campaign_id} not found"
        raise ValueError(msg)

    team_collab_enabled = "team-collab" in _execute_get_enabled_capabilities(
        conn, workspace_id=workspace_id
    )
    if team_collab_enabled:
        if norm_role not in ("admin", "editor"):
            msg = f"User {user_id} with role '{raw_role}' is forbidden from deciding topics"
            raise PermissionError(msg)
        return campaign

    if norm_role != "admin":
        msg = f"User {user_id} with role '{raw_role}' is forbidden from deciding topics"
        raise PermissionError(msg)

    creator_id = campaign.get("created_by")
    if str(user_id) != str(creator_id):
        msg = (
            f"User {user_id} is forbidden from deciding topics for campaign {campaign_id}; "
            f"only campaign creator {creator_id} is authorized"
        )
        raise PermissionError(msg)
    return campaign


def _execute_decide_topic(  # noqa: PLR0913
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    opportunity_id: uuid.UUID,
    decision: str,
    user_id: uuid.UUID,
    note: str | None = None,
) -> dict[str, Any]:
    """Execute topic approval or rejection with guarded transition, locks, and events."""
    norm_decision = _normalize_topic_decision(decision)

    opp = db.get_opportunity(conn, workspace_id=workspace_id, opportunity_id=opportunity_id)
    if not opp:
        msg = f"Opportunity {opportunity_id} not found"
        raise ValueError(msg)

    current_status = opp.get("status")
    if current_status != "scored":
        msg = f"Opportunity {opportunity_id} is in status '{current_status}', expected 'scored'"
        raise ValueError(msg)

    run_id = opp["run_id"]
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT campaign_id FROM runs
            WHERE workspace_id = %(workspace_id)s AND id = %(run_id)s
            FOR UPDATE
            """,
            {"workspace_id": workspace_id, "run_id": run_id},
        )
        run_row = cur.fetchone()
        if not run_row:
            msg = f"Run {run_id} not found"
            raise ValueError(msg)
        campaign_id = run_row[0]

    campaign = _validate_topic_approver(
        conn,
        workspace_id=workspace_id,
        user_id=user_id,
        campaign_id=campaign_id,
    )

    if norm_decision == "approved":
        articles_per_week = int(campaign.get("articles_per_week", 1))
        approved_count = db.count_approved_opportunities(
            conn, workspace_id=workspace_id, run_id=run_id
        )
        if approved_count >= articles_per_week:
            msg = (
                f"Approval limit reached: campaign allows {articles_per_week} "
                f"approved topic(s) per run"
            )
            raise ValueError(msg)

    decided_at = datetime.now(UTC)
    updated_opp = db.decide_opportunity(
        conn,
        workspace_id=workspace_id,
        opportunity_id=opportunity_id,
        decision=norm_decision,
        user_id=user_id,
        decided_at=decided_at,
        note=note,
    )
    if updated_opp is None:
        msg = (
            f"Opportunity {opportunity_id} could not be updated "
            "(concurrent update or status changed)"
        )
        raise ValueError(msg)

    events.emit(
        conn,
        workspace_id=workspace_id,
        event_type="topic.decided",
        entity_type="opportunity",
        entity_id=opportunity_id,
        payload={
            "opportunity_id": str(opportunity_id),
            "run_id": str(run_id),
            "campaign_id": str(campaign_id),
            "decision": norm_decision,
            "note": note,
            "rank": opp.get("rank"),
            "total": float(opp.get("total") or 0.0),
            "brief_queued": norm_decision == "approved",
        },
        actor_user_id=user_id,
    )
    return updated_opp


@_authorized
def decide_topic(  # noqa: PLR0913
    conn: psycopg.Connection[Any] | None = None,
    *,
    workspace_id: uuid.UUID,
    opportunity_id: uuid.UUID,
    decision: str,
    user_id: uuid.UUID,
    note: str | None = None,
    auto_brief: bool = False,
    offline: bool = False,
    research_depth: str | None = None,
) -> dict[str, Any]:
    """Approve or reject a scored opportunity and optionally generate its brief (F10, F12)."""

    def _run(c: psycopg.Connection[Any]) -> dict[str, Any]:
        updated = _execute_decide_topic(
            c,
            workspace_id=workspace_id,
            opportunity_id=opportunity_id,
            decision=decision,
            user_id=user_id,
            note=note,
        )
        if auto_brief and updated.get("status") == "approved":
            updated["brief"] = _execute_generate_brief(
                c,
                {
                    "workspace_id": workspace_id,
                    "opportunity_id": opportunity_id,
                    "user_id": user_id,
                    "offline": offline,
                    "research_depth": research_depth,
                },
            )
        return updated

    if conn is not None:
        return _run(conn)
    with db.get_connection() as managed_conn:
        return _run(managed_conn)


def _execute_bulk_reject_topics(  # noqa: PLR0913
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    run_id: uuid.UUID,
    user_id: uuid.UUID,
    opportunity_ids: list[uuid.UUID] | None = None,
    note: str | None = None,
) -> dict[str, Any]:
    run_row = db.get_run(conn, workspace_id=workspace_id, run_id=run_id)
    if not run_row:
        msg = f"Run {run_id} not found"
        raise ValueError(msg)
    _validate_topic_approver(
        conn,
        workspace_id=workspace_id,
        user_id=user_id,
        campaign_id=uuid.UUID(str(run_row["campaign_id"])),
    )
    allowed_set = {str(oid) for oid in opportunity_ids} if opportunity_ids is not None else None
    opps = db.list_opportunities(conn, workspace_id=workspace_id, run_id=run_id)
    rejected_ids: list[uuid.UUID] = []
    for opp in opps:
        if opp.get("status") != "scored":
            continue
        opp_id = uuid.UUID(str(opp["id"]))
        if allowed_set is not None and str(opp_id) not in allowed_set:
            continue
        _execute_decide_topic(
            conn,
            workspace_id=workspace_id,
            opportunity_id=opp_id,
            decision="rejected",
            user_id=user_id,
            note=note,
        )
        rejected_ids.append(opp_id)
    return {
        "run_id": run_id,
        "rejected_count": len(rejected_ids),
        "rejected_ids": rejected_ids,
    }


@_authorized
def bulk_reject_topics(  # noqa: PLR0913
    conn: psycopg.Connection[Any] | None = None,
    *,
    workspace_id: uuid.UUID,
    run_id: uuid.UUID,
    user_id: uuid.UUID,
    opportunity_ids: list[uuid.UUID] | None = None,
    note: str | None = None,
) -> dict[str, Any]:
    """Reject multiple remaining scored opportunities in a run atomically (ADR-035)."""
    if conn is not None:
        return _execute_bulk_reject_topics(
            conn,
            workspace_id=workspace_id,
            run_id=run_id,
            user_id=user_id,
            opportunity_ids=opportunity_ids,
            note=note,
        )
    with db.get_connection() as managed_conn:
        return _execute_bulk_reject_topics(
            managed_conn,
            workspace_id=workspace_id,
            run_id=run_id,
            user_id=user_id,
            opportunity_ids=opportunity_ids,
            note=note,
        )


def _execute_generate_brief(
    conn: psycopg.Connection[Any],
    params: dict[str, Any],
) -> dict[str, Any]:
    from engine import strategy

    workspace_id: uuid.UUID = params["workspace_id"]
    opportunity_id: uuid.UUID = params["opportunity_id"]
    user_id: uuid.UUID = params["user_id"]
    _execute_require_role(
        conn,
        workspace_id=workspace_id,
        user_id=user_id,
        allowed_roles=("admin", "editor"),
        action="generating briefs",
    )

    return strategy.brief(
        opportunity_id,
        conn=conn,
        workspace_id=workspace_id,
        revision_findings=params.get("revision_findings"),
        actor_user_id=user_id,
        offline=bool(params.get("offline", False)),
        llm_adapter=params.get("llm_adapter"),
        keyword_provider=params.get("keyword_provider"),
        news_search_adapter=params.get("news_search_adapter"),
        extractor_adapter=params.get("extractor_adapter"),
        format_slug=str(params.get("format_slug") or "blog"),
        funnel_stage=params.get("funnel_stage"),
        research_depth=params.get("research_depth"),
    )


@_authorized
def generate_brief(  # noqa: PLR0913
    conn: psycopg.Connection[Any] | None = None,
    *,
    workspace_id: uuid.UUID,
    opportunity_id: uuid.UUID,
    user_id: uuid.UUID,
    offline: bool = False,
    llm_adapter: LLMPort | None = None,
    keyword_provider: KeywordProviderPort | None = None,
    news_search_adapter: NewsSearchPort | None = None,
    extractor_adapter: ExtractorPort | None = None,
    format_slug: str = "blog",
    funnel_stage: str | None = None,
    research_depth: str | None = None,
) -> dict[str, Any]:
    """Generate a grounded, brand-pinned editorial brief for an approved topic (F12 AC1-AC3)."""
    params = {
        "workspace_id": workspace_id,
        "opportunity_id": opportunity_id,
        "user_id": user_id,
        "offline": offline,
        "llm_adapter": llm_adapter,
        "keyword_provider": keyword_provider,
        "news_search_adapter": news_search_adapter,
        "extractor_adapter": extractor_adapter,
        "format_slug": format_slug,
        "funnel_stage": funnel_stage,
        "research_depth": research_depth,
    }
    if conn is not None:
        return _execute_generate_brief(conn, params)
    with db.get_connection() as managed_conn:
        return _execute_generate_brief(managed_conn, params)


def _execute_revise_brief(
    conn: psycopg.Connection[Any],
    params: dict[str, Any],
) -> dict[str, Any]:
    workspace_id: uuid.UUID = params["workspace_id"]
    opportunity_id: uuid.UUID = params["opportunity_id"]
    user_id: uuid.UUID = params["user_id"]
    findings: list[dict[str, Any] | str] = list(params.get("findings") or [])

    require_member(conn, workspace_id=workspace_id, user_id=user_id)
    if not findings:
        msg = "Revision findings cannot be empty when routing REVISION to brief"
        raise ValueError(msg)

    existing = db.get_latest_brief_for_opportunity(
        conn, workspace_id=workspace_id, opportunity_id=opportunity_id
    )
    if existing is None:
        msg = f"Cannot revise brief for opportunity {opportunity_id}: no prior brief version exists"
        raise ValueError(msg)

    stored = existing.get("payload") or {}
    if not params.get("format_slug"):
        config.require_stored_format_pack(stored.get("format"), opportunity_id=opportunity_id)
    params_with_findings = {
        **params,
        "revision_findings": findings,
        "format_slug": params.get("format_slug") or stored.get("format"),
        "funnel_stage": params.get("funnel_stage") or stored.get("funnel_stage"),
        "research_depth": params.get("research_depth") or stored.get("research_depth"),
    }
    return _execute_generate_brief(conn, params_with_findings)


@_authorized
def revise_brief(  # noqa: PLR0913
    conn: psycopg.Connection[Any] | None = None,
    *,
    workspace_id: uuid.UUID,
    opportunity_id: uuid.UUID,
    user_id: uuid.UUID,
    findings: list[dict[str, Any] | str],
    offline: bool = False,
    llm_adapter: LLMPort | None = None,
    keyword_provider: KeywordProviderPort | None = None,
    news_search_adapter: NewsSearchPort | None = None,
    extractor_adapter: ExtractorPort | None = None,
) -> dict[str, Any]:
    """Create a new brief version (v+1) incorporating evaluator REVISION findings (F12 AC4)."""
    params = {
        "workspace_id": workspace_id,
        "opportunity_id": opportunity_id,
        "user_id": user_id,
        "findings": findings,
        "offline": offline,
        "llm_adapter": llm_adapter,
        "keyword_provider": keyword_provider,
        "news_search_adapter": news_search_adapter,
        "extractor_adapter": extractor_adapter,
    }
    if conn is not None:
        return _execute_revise_brief(conn, params)
    with db.get_connection() as managed_conn:
        return _execute_revise_brief(managed_conn, params)


def get_latest_brief(
    conn: psycopg.Connection[Any] | None = None,
    *,
    workspace_id: uuid.UUID,
    opportunity_id: uuid.UUID,
    user_id: uuid.UUID,
) -> dict[str, Any] | None:
    """Return latest brief version for an opportunity visible to workspace member."""
    if conn is not None:
        require_member(conn, workspace_id=workspace_id, user_id=user_id)
        return db.get_latest_brief_for_opportunity(
            conn, workspace_id=workspace_id, opportunity_id=opportunity_id
        )
    with db.get_connection() as managed_conn:
        require_member(managed_conn, workspace_id=workspace_id, user_id=user_id)
        return db.get_latest_brief_for_opportunity(
            managed_conn, workspace_id=workspace_id, opportunity_id=opportunity_id
        )


def list_briefs(
    conn: psycopg.Connection[Any] | None = None,
    *,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
    opportunity_id: uuid.UUID | None = None,
) -> list[dict[str, Any]]:
    """List brief versions for a workspace (or single opportunity), verifying membership."""
    if conn is not None:
        require_member(conn, workspace_id=workspace_id, user_id=user_id)
        return db.list_briefs(conn, workspace_id=workspace_id, opportunity_id=opportunity_id)
    with db.get_connection() as managed_conn:
        require_member(managed_conn, workspace_id=workspace_id, user_id=user_id)
        return db.list_briefs(
            managed_conn, workspace_id=workspace_id, opportunity_id=opportunity_id
        )


def _execute_write_draft(
    conn: psycopg.Connection[Any],
    params: dict[str, Any],
) -> dict[str, Any]:
    from engine.production import writer as writer_module

    workspace_id: uuid.UUID = params["workspace_id"]
    brief_id: uuid.UUID = params["brief_id"]
    user_id: uuid.UUID = params["user_id"]
    _execute_require_role(
        conn,
        workspace_id=workspace_id,
        user_id=user_id,
        allowed_roles=("admin", "editor"),
        action="writing drafts",
    )

    return writer_module.write(
        brief_id,
        params.get("findings"),
        conn=conn,
        workspace_id=workspace_id,
        actor_user_id=user_id,
        offline=bool(params.get("offline", False)),
        llm_adapter=params.get("llm_adapter"),
        model=params.get("model"),
    )


@_authorized
def write_draft(  # noqa: PLR0913
    conn: psycopg.Connection[Any] | None = None,
    *,
    workspace_id: uuid.UUID,
    brief_id: uuid.UUID,
    user_id: uuid.UUID,
    findings: list[Any] | None = None,
    offline: bool = False,
    llm_adapter: LLMPort | None = None,
    model: str | None = None,
) -> dict[str, Any]:
    """Generate and persist a sourced article draft and claims for a brief (F13 AC1-AC3, AC5)."""
    params = {
        "workspace_id": workspace_id,
        "brief_id": brief_id,
        "user_id": user_id,
        "findings": findings,
        "offline": offline,
        "llm_adapter": llm_adapter,
        "model": model,
    }
    if conn is not None:
        return _execute_write_draft(conn, params)
    with db.get_connection() as managed_conn:
        return _execute_write_draft(managed_conn, params)


def _execute_revise_draft(
    conn: psycopg.Connection[Any],
    params: dict[str, Any],
) -> dict[str, Any]:
    workspace_id: uuid.UUID = params["workspace_id"]
    brief_id: uuid.UUID = params["brief_id"]
    user_id: uuid.UUID = params["user_id"]
    findings: list[Any] = list(params.get("findings") or [])

    require_member(conn, workspace_id=workspace_id, user_id=user_id)
    if not findings:
        msg = "Revision findings cannot be empty when revising a draft"
        raise ValueError(msg)

    existing = db.get_latest_draft_for_brief(conn, workspace_id=workspace_id, brief_id=brief_id)
    if existing is None:
        msg = f"Cannot revise draft for brief {brief_id}: no prior draft revision exists"
        raise ValueError(msg)

    return _execute_write_draft(conn, {**params, "findings": findings})


@_authorized
def revise_draft(  # noqa: PLR0913
    conn: psycopg.Connection[Any] | None = None,
    *,
    workspace_id: uuid.UUID,
    brief_id: uuid.UUID,
    user_id: uuid.UUID,
    findings: list[Any],
    offline: bool = False,
    llm_adapter: LLMPort | None = None,
    model: str | None = None,
) -> dict[str, Any]:
    """Create a new draft revision (revision+1, max 2) with evaluator findings (F13 AC3)."""
    params = {
        "workspace_id": workspace_id,
        "brief_id": brief_id,
        "user_id": user_id,
        "findings": findings,
        "offline": offline,
        "llm_adapter": llm_adapter,
        "model": model,
    }
    if conn is not None:
        return _execute_revise_draft(conn, params)
    with db.get_connection() as managed_conn:
        return _execute_revise_draft(managed_conn, params)


EDITABLE_DRAFT_FIELDS = ("title", "meta_description", "body_md")
AI_ACTION_TARGETS = ("integrated", "local", "chat")


class AiProposalConflict(ValueError):  # noqa: N818 - a 409 conflict, not an error class name
    """A stored AI proposal is stale, already decided or lost a race (ADR-047)."""


class DraftChanged(Exception):  # noqa: N818 - reads as the conflict it reports
    """The saved body is not the one an AI action read: Accept would overwrite an edit."""


class ProposalDraftChanged(DraftChanged):
    """The draft was saved after an open-chat proposal was checked (#221)."""


def _body_sha256(payload: Mapping[str, Any]) -> str:
    return hashlib.sha256(str(payload.get("body_md", "")).encode("utf-8")).hexdigest()


def _edit_event_payload(
    draft_id: uuid.UUID,
    changes: Mapping[str, Any],
    ai_action: Mapping[str, Any] | None,
    proposal_id: uuid.UUID | None = None,
) -> dict[str, Any]:
    """`draft.edited` payload; `ai_action` is what the client says, unchecked.

    A stored proposal (S15) is verified: `proposal_id` and `target` come from the server.
    """
    payload: dict[str, Any] = {"draft_id": str(draft_id), "fields": sorted(changes)}
    if proposal_id is not None:
        payload |= {"proposal_id": str(proposal_id), "target": "chat"}
    if ai_action is not None:
        kind, target = ai_action.get("kind"), ai_action.get("target")
        if kind not in DRAFT_AI_ACTION_KINDS or target not in AI_ACTION_TARGETS:
            msg = "ai_action needs a draft action kind and a target"
            raise ValueError(msg)
        if kind == "image_prompt":
            msg = "image_prompt results are saved with update_image_slot"
            raise ValueError(msg)
        payload["ai_action"] = {"kind": kind, "target": target, "unverified": True}
    return payload


def _execute_edit_draft(conn: psycopg.Connection[Any], params: dict[str, Any]) -> dict[str, Any]:
    workspace_id: uuid.UUID = params["workspace_id"]
    draft_id: uuid.UUID = params["draft_id"]
    changes: dict[str, Any] = params["changes"]
    if not changes or set(changes) - set(EDITABLE_DRAFT_FIELDS):
        msg = f"Only {', '.join(EDITABLE_DRAFT_FIELDS)} can be edited"
        raise ValueError(msg)
    if any(not isinstance(v, str) or not v.strip() for v in changes.values()):
        msg = "Edited fields cannot be empty"
        raise ValueError(msg)
    expected_sha: str | None = params.get("expected_body_sha256")
    event_payload = _edit_event_payload(
        draft_id, changes, params.get("ai_action"), params.get("proposal_id")
    )

    with conn.transaction():
        current = db.get_draft(conn, workspace_id=workspace_id, draft_id=draft_id)
        if current is None:
            msg = f"Draft {draft_id} not found"
            raise LookupError(msg)
        if current["status"] not in db.EDITABLE_DRAFT_STATUSES:
            msg = f"Draft {draft_id} in status '{current['status']}' cannot be edited"
            raise ValueError(msg)
        if expected_sha is not None and _body_sha256(current["payload"]) != expected_sha:
            raise DraftChanged(f"Draft {draft_id} was saved after the AI read it")
        updated = db.update_draft_payload(
            conn,
            workspace_id=workspace_id,
            draft_id=draft_id,
            changes=changes,
            # The UPDATE re-checks the body, so a save between the read and here loses too.
            expected_body_md=(
                None if expected_sha is None else str(current["payload"].get("body_md", ""))
            ),
        )
        if updated is None and expected_sha is not None:  # #205: saved or revised since read
            conflict = ProposalDraftChanged if params.get("proposal_id") else DraftChanged
            raise conflict(f"Draft {draft_id} changed after the AI read it")
        if updated is None:
            msg = f"Draft {draft_id} is not the latest revision"
            raise ValueError(msg)
        events.emit(
            conn,
            workspace_id=workspace_id,
            event_type="draft.edited",
            entity_type="draft",
            entity_id=draft_id,
            payload=event_payload,
            actor_user_id=params["user_id"],
        )
    return updated


@_authorized
def edit_draft(  # noqa: PLR0913
    conn: psycopg.Connection[Any] | None = None,
    *,
    workspace_id: uuid.UUID,
    draft_id: uuid.UUID,
    user_id: uuid.UUID,
    changes: dict[str, Any],
    expected_body_sha256: str | None = None,
    ai_action: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Save a human edit; the draft returns to 'draft' and needs a new quality check (M15-03).

    An accepted AI proposal passes `expected_body_sha256` (the body the action read) and
    `ai_action`: a body saved since raises `DraftChanged` and nothing is written (ADR-047).
    """
    params = {
        "workspace_id": workspace_id,
        "draft_id": draft_id,
        "user_id": user_id,
        "changes": changes,
        "expected_body_sha256": expected_body_sha256,
        "ai_action": ai_action,
    }
    if conn is not None:
        return _execute_edit_draft(conn, params)
    with db.get_connection() as managed_conn:
        return _execute_edit_draft(managed_conn, params)


_IMAGE_SLOT_TEXT_FIELDS = ("alt_text", "prompt")


def _image_slot_changes(params: dict[str, Any]) -> dict[str, str]:
    changes = {
        k: params[k] for k in ("asset_url", *_IMAGE_SLOT_TEXT_FIELDS) if params[k] is not None
    }
    if not changes:
        msg = "Nothing to change on the image slot"
        raise ValueError(msg)
    if not changes.get("prompt", "x").strip():
        msg = "The image prompt cannot be empty"
        raise ValueError(msg)
    if "asset_url" in changes:
        try:
            safe_http.validate_safe_url(changes["asset_url"], is_production=True)
        except safe_http.SafeHTTPError as exc:
            msg = "asset_url must be a public https address"
            raise ValueError(msg) from exc
    return changes


def _slot_event_payload(params: Mapping[str, Any], changes: Mapping[str, Any]) -> dict[str, Any]:
    """Slot event payload; a chat proposal or an AI action it came from is named (#211)."""
    payload = {"draft_id": str(params["draft_id"]), "slot_id": params["slot_id"]}
    payload["fields"] = sorted(changes)
    if params.get("proposal_id"):
        return payload | {"proposal_id": str(params["proposal_id"]), "target": "chat"}
    ai_action = params.get("ai_action")
    if ai_action is None:
        return payload
    if (
        ai_action.get("kind") != "image_prompt"
        or ai_action.get("target") not in AI_ACTION_TARGETS
        or "prompt" not in changes
    ):
        msg = "ai_action on an image slot needs kind image_prompt, a target and a new prompt"
        raise ValueError(msg)
    kind, target = ai_action["kind"], ai_action["target"]
    return payload | {"ai_action": {"kind": kind, "target": target, "unverified": True}}


def _execute_update_image_slot(
    conn: psycopg.Connection[Any], params: dict[str, Any]
) -> dict[str, Any]:
    workspace_id, draft_id, slot_id = params["workspace_id"], params["draft_id"], params["slot_id"]
    changes = _image_slot_changes(params)
    _slot_event_payload(params, changes)  # refuse a bad ai_action before any write
    text_edit = any(k in changes for k in _IMAGE_SLOT_TEXT_FIELDS)
    allowed = db.EDITABLE_DRAFT_STATUSES if text_edit else (*db.EDITABLE_DRAFT_STATUSES, "approved")
    base_sha = params.get("base_prompt_sha256")
    with conn.transaction():
        if base_sha is not None:  # #211: no save may land between the check and the write
            db.lock_draft(conn, workspace_id=workspace_id, draft_id=draft_id)
        current = db.get_draft(conn, workspace_id=workspace_id, draft_id=draft_id)
        if current is None:
            msg = f"Draft {draft_id} not found"
            raise LookupError(msg)
        if not any(s.get("id") == slot_id for s in current["payload"].get("image_slots") or []):
            msg = f"Image slot '{slot_id}' not found"
            raise LookupError(msg)
        if current["status"] not in allowed:
            msg = f"Draft {draft_id} in status '{current['status']}' cannot be edited"
            raise ValueError(msg)
        if base_sha is not None and _slot_prompt_sha256(current["payload"], slot_id) != base_sha:
            raise DraftChanged(f"The prompt of slot '{slot_id}' changed after the AI read it")
        updated = db.update_image_slot_payload(
            conn,
            workspace_id=workspace_id,
            draft_id=draft_id,
            slot_id=slot_id,
            changes=changes,
            expected_status=current["status"],
            allowed_statuses=allowed,
            reset_status=text_edit,
        )
        if updated is None:
            msg = f"Draft {draft_id} is not the latest revision or changed meanwhile"
            raise ValueError(msg)
        events.emit(
            conn,
            workspace_id=workspace_id,
            event_type="draft.edited" if text_edit else "draft.image_asset_set",
            entity_type="draft",
            entity_id=draft_id,
            payload=_slot_event_payload(params, changes),
            actor_user_id=params["user_id"],
        )
    return updated


@_authorized
def update_image_slot(  # noqa: PLR0913
    conn: psycopg.Connection[Any] | None = None,
    *,
    workspace_id: uuid.UUID,
    draft_id: uuid.UUID,
    user_id: uuid.UUID,
    slot_id: str,
    asset_url: str | None = None,
    alt_text: str | None = None,
    prompt: str | None = None,
    ai_action: Mapping[str, Any] | None = None,
    base_prompt_sha256: str | None = None,
) -> dict[str, Any]:
    """Change one image slot of the latest draft revision (M18-06 S8a, ADR-048).

    `asset_url` alone keeps the status (also on 'approved'); `alt_text` or `prompt` follow the
    inline-edit rules and return the draft to 'draft'. An accepted `image_prompt` result
    passes `ai_action`, stored in the event as unverified client metadata, and
    `base_prompt_sha256` (the run's `base_body_sha256`): a slot prompt saved since raises
    `DraftChanged` (#211).
    """
    params = {
        "workspace_id": workspace_id,
        "draft_id": draft_id,
        "user_id": user_id,
        "slot_id": slot_id,
        "asset_url": asset_url,
        "alt_text": alt_text,
        "prompt": prompt,
        "ai_action": ai_action,
        "base_prompt_sha256": base_prompt_sha256,
    }
    if conn is not None:
        return _execute_update_image_slot(conn, params)
    with db.get_connection() as managed_conn:
        return _execute_update_image_slot(managed_conn, params)


DRAFT_AI_ACTION_KINDS = (
    "apply_findings",
    "change_request",
    "improve",
    "simplify",
    "seo_optimize",
    "adapt_brand",
    "image_prompt",
)
AI_INSTRUCTIONS_MAX = 4_000  # same cap as the REST route
_BRAND_RULE_KEYS = ("voice", "prohibited_claims", "prohibited_phrases", "cta_rules")
_BRIEF_SUMMARY_KEYS = ("topic", "angle", "target_audience", "cta_goal")
_FINDING_KEYS = ("criterion", "severity", "detail", "quote")


def _ai_action_passage(passage: Mapping[str, Any]) -> dict[str, Any]:
    text, occurrence = passage.get("text"), passage.get("occurrence", 0)
    if not isinstance(text, str) or not text.strip():
        msg = "The passage needs its text"
        raise ValueError(msg)
    if isinstance(occurrence, bool) or not isinstance(occurrence, int) or occurrence < 0:
        msg = "The passage occurrence must be 0 or more"
        raise ValueError(msg)
    return {"text": text, "occurrence": occurrence}


def _ai_action_findings(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    draft_id: uuid.UUID,
    refs: Sequence[Mapping[str, Any]],
) -> list[dict[str, Any]]:
    """Findings picked by (source, index) from the stored reports, never sent by the client."""
    reports = {
        "quality": db.get_quality_report(conn, workspace_id=workspace_id, draft_id=draft_id),
        "review": db.get_review_report(conn, workspace_id=workspace_id, draft_id=draft_id),
    }
    picked: list[dict[str, Any]] = []
    for ref in refs:
        items = (reports.get(str(ref.get("source"))) or {}).get("findings") or []
        index = ref.get("index")
        if isinstance(index, bool) or not isinstance(index, int) or not 0 <= index < len(items):
            msg = f"No {ref.get('source')} finding {index} on this draft"
            raise ValueError(msg)
        picked.append({k: items[index][k] for k in _FINDING_KEYS if items[index].get(k)})
    if not picked:
        msg = "Choose one or more findings to apply"
        raise ValueError(msg)
    return picked


def _ai_action_instructions(params: Mapping[str, Any]) -> str:
    instructions = (params.get("instructions") or "").strip()
    if len(instructions) > AI_INSTRUCTIONS_MAX:
        msg = f"Instructions are longer than {AI_INSTRUCTIONS_MAX} characters"
        raise ValueError(msg)
    return str(instructions)


def _ai_action_extra(
    conn: psycopg.Connection[Any],
    ctx: Mapping[str, Any],
    params: Mapping[str, Any],
) -> dict[str, Any]:
    brief = ctx["brief_payload"] or {}
    extra: dict[str, Any] = {
        "brand_rules": {k: params["brand"].get(k) for k in _BRAND_RULE_KEYS},
        "brief_summary": {k: brief.get(k) for k in _BRIEF_SUMMARY_KEYS},
    }
    instructions = _ai_action_instructions(params)
    if params["kind"] == "change_request" and not instructions:
        msg = "Say what to change"
        raise ValueError(msg)
    if instructions:
        extra["instructions"] = instructions
    if params.get("passage") is not None:
        extra["passage"] = _ai_action_passage(params["passage"])
    if params["kind"] != "apply_findings":
        if params.get("findings"):
            msg = "Findings go only with apply_findings"
            raise ValueError(msg)
    else:
        extra["findings"] = _ai_action_findings(
            conn,
            workspace_id=params["workspace_id"],
            draft_id=params["draft_id"],
            refs=params.get("findings") or [],
        )
    return extra


def _ai_action_envelope(
    *,
    template_id: str,
    prompt_version: str,
    template: str,
    input_payload: dict[str, Any],
    output_schema: dict[str, Any],
) -> dict[str, Any]:
    """The assembled action every target uses: template, input and the text of both (ADR-047)."""
    from engine import llm as llm_mod

    return {
        "template_id": template_id,
        "prompt_version": prompt_version,
        "input": input_payload,
        "prompt_text": llm_mod.format_prompt_input(template, input_payload),
        "output_schema": output_schema,
    }


def _assemble_draft_ai_action(
    conn: psycopg.Connection[Any], params: dict[str, Any]
) -> dict[str, Any]:
    """One assembly for every target: template + JSON input from the saved draft."""
    kind = params["kind"]
    if kind in BRIEF_AI_ACTION_KINDS:
        msg = f"'{kind}' is a brief action: use build_brief_ai_action"
        raise ValueError(msg)
    if kind not in DRAFT_AI_ACTION_KINDS:
        msg = f"Unknown draft AI action '{kind}'. Use one of: {', '.join(DRAFT_AI_ACTION_KINDS)}"
        raise ValueError(msg)
    if (kind == "image_prompt") != (params.get("slot_id") is not None):
        msg = "image_prompt needs a slot_id; other actions take no slot_id"
        raise ValueError(msg)
    ws_id = params["workspace_id"]
    ctx = db.get_draft_evaluation_context(conn, workspace_id=ws_id, draft_id=params["draft_id"])
    if ctx is None:
        msg = f"Draft {params['draft_id']} not found"
        raise LookupError(msg)
    brand_row = db.get_current_brand_profile(conn, workspace_id=ws_id)
    params["brand"] = brand_row["payload"] if brand_row else ctx["brand_payload"]
    action = (
        _image_prompt_action(ctx, params)
        if kind == "image_prompt"
        else _rewrite_action(conn, ctx, params)
    )
    return {
        "base_revision": ctx["revision"],
        "base_body_sha256": _body_sha256(ctx["draft_payload"]),
        **action,
    }


def _find_image_slot(payload: Mapping[str, Any], slot_id: str) -> dict[str, Any]:
    slot = next((s for s in payload.get("image_slots") or [] if s.get("id") == slot_id), None)
    if slot is None:
        msg = f"Image slot '{slot_id}' not found"
        raise LookupError(msg)
    return dict(slot)


def _image_prompt_action(ctx: Mapping[str, Any], params: Mapping[str, Any]) -> dict[str, Any]:
    """`image_prompt`: one slot, the passage at its marker and the brand voice (#211)."""
    from engine.production import image_prompt as image_mod

    draft = ctx["draft_payload"]
    input_payload = image_mod.build_image_prompt_input(
        slot=_find_image_slot(draft, params["slot_id"]),
        body_md=str(draft.get("body_md", "")),
        draft_title=str(draft.get("title", "")),
        brand_voice=params["brand"].get("voice"),
        locale=str(ctx["campaign_locale"]),
        instructions=_ai_action_instructions(params),
    )
    template, version = image_mod.get_image_prompt_prompt_and_version()
    return {
        "kind": "image_prompt",
        "slot_id": params["slot_id"],
        # The text the AI read is the slot prompt: proposals check it for staleness.
        "base_body_sha256": _slot_prompt_sha256(draft, params["slot_id"]),
        **_ai_action_envelope(
            template_id="image_prompt",
            prompt_version=version,
            template=template,
            input_payload=input_payload,
            output_schema=ImagePromptProposal.model_json_schema(),
        ),
    }


def _rewrite_action(
    conn: psycopg.Connection[Any], ctx: Mapping[str, Any], params: dict[str, Any]
) -> dict[str, Any]:
    from engine.production import rewrite as rewrite_mod

    kind = params["kind"]
    extra = _ai_action_extra(conn, ctx, params)
    adapt = kind == "adapt_brand"
    input_payload = rewrite_mod.build_rewrite_input(
        {k: v for k, v in ctx["draft_payload"].items() if k in ContentDraft.model_fields},
        mode=kind,
        primary_keyword=(ctx["brief_payload"] or {}).get("primary_keyword"),
        locale=str(ctx["campaign_locale"]),
        target_brand=params["brand"] if adapt else None,
        target_industry=(
            config.resolve_industry_pack_dict(ctx["industry_pack"], ctx["workspace_config"])
            if adapt
            else None
        ),
        extra=extra,
    )
    template, version = rewrite_mod.get_rewrite_prompt_and_version()
    return {
        "kind": kind,
        **_ai_action_envelope(
            template_id="rewrite_draft",
            prompt_version=version,
            template=template,
            input_payload=input_payload,
            output_schema=ContentDraft.model_json_schema(),
        ),
    }


def _ai_action_estimate(  # noqa: PLR0913
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    prompt_text: str,
    draft_json: str = "",
    stage: str = "write",
    tokens_out: int | None = None,
) -> dict[str, Any]:
    """US$ estimate from the 90-day paid rate of the integrated `llm`; no LLM call (design §8)."""
    from engine.integrations.openrouter import OpenRouterLLM

    row = effective_integration(conn, workspace_id=workspace_id, port="llm")
    plugin_cls = get_plugin("llm", row["plugin"]) if row else OpenRouterLLM
    est: dict[str, Any] = {
        "status": "not_tracked",
        "cost_usd": None,
        "tokens_in": math.ceil(len(prompt_text) / 4),
        "tokens_out": (
            math.ceil(Decimal(math.ceil(len(draft_json) / 4)) * Decimal("1.1"))
            if tokens_out is None
            else tokens_out
        ),
        "calls": 0,
        "vendor": row["plugin"] if row else "openrouter",
        "model": None,
    }
    if not getattr(plugin_cls, "reports_real_cost", False):
        return est
    stored = (row or {}).get("settings") or {}
    settings = OpenRouterLLM.Settings(
        **{k: stored[k] for k in ("default_model", "models_by_stage") if k in stored}
    )
    est["model"] = settings.models_by_stage.get(stage, settings.default_model)
    for model in (est["model"], None):
        cost, tokens, calls = db.get_paid_llm_rate(
            conn, workspace_id=workspace_id, stage=stage, vendor=est["vendor"], model=model
        )
        if calls:
            amount = Decimal(est["tokens_in"] + est["tokens_out"]) * cost / tokens
            est.update(
                status="estimated", calls=calls, cost_usd=str(amount.quantize(Decimal("0.000001")))
            )
            return est
    est["status"] = "unknown"
    return est


def _monthly_budget_view(conn: psycopg.Connection[Any], workspace_id: uuid.UUID) -> dict[str, Any]:
    campaign = budget.primary_campaign(db.list_campaigns(conn, workspace_id=workspace_id))
    spend = db.get_monthly_spend(conn, workspace_id=workspace_id).quantize(Decimal("0.01"))
    assert campaign is not None  # noqa: S101 - a draft implies a run, so a campaign
    cap = Decimal(str(campaign["monthly_cap_usd"])).quantize(Decimal("0.01"))
    return {
        "monthly_cap_usd": str(cap),
        "monthly_spend_usd": str(spend),
        "monthly_remaining_usd": str(max(Decimal(0), cap - spend)),
    }


def _answer_json(action: Mapping[str, Any]) -> str:
    """What the answer is as long as: the slot for `image_prompt`, else the draft."""
    about = action["input"]["slot" if action["kind"] == "image_prompt" else "draft"]
    return json.dumps(about, ensure_ascii=False)


def _execute_build_ai_action(
    conn: psycopg.Connection[Any], params: dict[str, Any]
) -> dict[str, Any]:
    action = _assemble_draft_ai_action(conn, params)
    action["estimate"] = _ai_action_estimate(
        conn,
        workspace_id=params["workspace_id"],
        prompt_text=action["prompt_text"],
        draft_json=_answer_json(action),
    )
    action["budget"] = _monthly_budget_view(conn, params["workspace_id"])
    return action


@_authorized
def build_ai_action(  # noqa: PLR0913
    conn: psycopg.Connection[Any] | None = None,
    *,
    workspace_id: uuid.UUID,
    draft_id: uuid.UUID,
    user_id: uuid.UUID,
    kind: str,
    instructions: str | None = None,
    passage: Mapping[str, Any] | None = None,
    findings: Sequence[Mapping[str, Any]] | None = None,
    slot_id: str | None = None,
) -> dict[str, Any]:
    """Send to AI preview of a draft action: prompt, estimate and budget; no LLM call (ADR-047).

    Any member may preview and copy the prompt; the result is accepted only through
    `edit_draft`, or `update_image_slot` for `image_prompt` (editor and above), so nothing
    here changes the draft or spends.
    """
    params = {
        "workspace_id": workspace_id,
        "draft_id": draft_id,
        "kind": kind,
        "instructions": instructions,
        "passage": passage,
        "findings": findings,
        "slot_id": slot_id,
    }
    del user_id
    if conn is not None:
        return _execute_build_ai_action(conn, params)
    with db.get_connection() as managed_conn:
        return _execute_build_ai_action(managed_conn, params)


AI_ACTION_COST_MARGIN = Decimal("1.5")


def _check_ai_action_cost(
    conn: psycopg.Connection[Any], params: Mapping[str, Any], estimate: Mapping[str, Any]
) -> None:
    """Unknown cost needs the member's confirmation; a known one the projected cap check."""
    if estimate["status"] != "estimated" and not params["confirm_unknown_cost"]:
        msg = "The cost of this action is unknown: send it with confirm_unknown_cost"
        raise ValueError(msg)
    ws_id = params["workspace_id"]
    campaign = budget.primary_campaign(db.list_campaigns(conn, workspace_id=ws_id))
    assert campaign is not None  # noqa: S101 - a draft implies a run, so a campaign
    cost = Decimal(estimate["cost_usd"] or 0)
    budget.check_monthly_budget(
        conn,
        workspace_id=ws_id,
        monthly_cap_usd=Decimal(str(campaign["monthly_cap_usd"])),
        estimated_cost=cost * AI_ACTION_COST_MARGIN,
    )


def _check_idea_run_cap(
    conn: psycopg.Connection[Any], params: Mapping[str, Any], estimate: Mapping[str, Any]
) -> None:
    """The brief and the draft are metered on the idea's run, so its run cap applies too."""
    ws_id = params["workspace_id"]
    opp = db.get_opportunity_context(
        conn, workspace_id=ws_id, opportunity_id=params["opportunity_id"]
    )
    run = db.get_run(conn, workspace_id=ws_id, run_id=opp["run_id"]) if opp else None
    if run is not None:
        budget.check_run_budget(
            conn,
            workspace_id=ws_id,
            run_id=run["id"],
            run_cap_usd=Decimal(str(run["run_cap_usd"])),
            estimated_cost=Decimal(estimate["cost_usd"] or 0) * AI_ACTION_COST_MARGIN,
            move_to_blocked=False,
        )


def _execute_run_ai_action(conn: psycopg.Connection[Any], params: dict[str, Any]) -> dict[str, Any]:
    local = params["target"] == "local"
    if params["target"] not in ("integrated", "local"):
        msg = "Only the integrated and local targets run here; the open chat runs in your own app"
        raise ValueError(msg)
    ws_id, draft_id = params["workspace_id"], params["draft_id"]
    row = db.get_draft(conn, workspace_id=ws_id, draft_id=draft_id)
    if row is None:
        msg = f"Draft {draft_id} not found"
        raise LookupError(msg)
    if row["status"] not in db.EDITABLE_DRAFT_STATUSES:
        msg = f"Draft {draft_id} in status '{row['status']}' cannot be changed by an AI action"
        raise ValueError(msg)
    latest = db.get_latest_draft_for_brief(conn, workspace_id=ws_id, brief_id=row["brief_id"])
    if latest is None or latest["id"] != row["id"]:  # #205: Accept could never save it
        msg = f"Draft {draft_id} is not the latest revision; open the latest one"
        raise ValueError(msg)
    action = _assemble_draft_ai_action(conn, params)
    if local:  # US$ 0 on the member's own app: nothing to confirm or project (ADR-047)
        estimate: dict[str, Any] = {"status": "free", "cost_usd": "0.000000", "calls": 0}
    else:
        estimate = _ai_action_estimate(
            conn,
            workspace_id=ws_id,
            prompt_text=action["prompt_text"],
            draft_json=_answer_json(action),
        )
        _check_ai_action_cost(conn, params, estimate)
    out = {
        "kind": action["kind"],
        "target": params["target"],
        "proposal": _ai_action_call(conn, params, action),
        "base_body_sha256": action["base_body_sha256"],
        "estimate": estimate,
    }
    return out | ({"slot_id": action["slot_id"]} if "slot_id" in action else {})


def _ai_action_call(
    conn: psycopg.Connection[Any], params: Mapping[str, Any], action: Mapping[str, Any]
) -> dict[str, Any]:
    """The one LLM call of a run; it writes the `usage_ledger` row with the template tag."""
    from engine import llm as llm_mod
    from engine.production import image_prompt as image_mod
    from engine.production import rewrite as rewrite_mod

    image = action["kind"] == "image_prompt"
    local = params["target"] == "local"
    template = (
        image_mod.get_image_prompt_prompt_and_version()
        if image
        else rewrite_mod.get_rewrite_prompt_and_version()
    )[0]
    answer = llm_mod.structured_call(
        stage="write",
        model_cls=ImagePromptProposal if image else ContentDraft,
        prompt=template,
        input=action["input"],
        workspace_id=params["workspace_id"],
        conn=conn,
        plugin=None if local else params["llm_adapter"],
        reasoning_effort="high",
        prompt_version=action["prompt_version"],
        entity=("draft", params["draft_id"]),
        port="llm_local" if local else "llm",
    ).model_dump()
    return answer if image else {f: answer[f] for f in EDITABLE_DRAFT_FIELDS}


@_authorized
def run_ai_action(  # noqa: PLR0913
    conn: psycopg.Connection[Any] | None = None,
    *,
    workspace_id: uuid.UUID,
    draft_id: uuid.UUID,
    user_id: uuid.UUID,
    kind: str,
    target: str,
    instructions: str | None = None,
    passage: Mapping[str, Any] | None = None,
    findings: Sequence[Mapping[str, Any]] | None = None,
    confirm_unknown_cost: bool = False,
    llm_adapter: LLMPort | None = None,
    slot_id: str | None = None,
) -> dict[str, Any]:
    """Run a draft AI action on the integrated `llm` and return a proposal (ADR-047).

    The draft, its revision and status stay as they are: the member accepts the proposal
    through `edit_draft` (`update_image_slot` for `image_prompt`). Before any call: the draft
    must be editable, the estimate must be known or `confirm_unknown_cost` set, and month
    spend + 1.5 x the estimate must stay under the monthly cap (ADR-016). The call writes
    one `usage_ledger` row.
    """
    params = {
        "workspace_id": workspace_id,
        "draft_id": draft_id,
        "kind": kind,
        "target": target,
        "instructions": instructions,
        "passage": passage,
        "findings": findings,
        "confirm_unknown_cost": confirm_unknown_cost,
        "llm_adapter": llm_adapter,
        "slot_id": slot_id,
    }
    del user_id
    if conn is not None:
        return _execute_run_ai_action(conn, params)
    with db.get_connection() as managed_conn:
        return _execute_run_ai_action(managed_conn, params)


# Same caps as the REST edit and Send to AI routes (routes_editorial.py), now also on MCP.
PROPOSAL_FIELD_LIMITS = {"body_md": 200_000, "title": 300, "meta_description": 500, "note": 2_000}
MAX_PENDING_PROPOSALS = 20
_SHA256_HEX = re.compile(r"[0-9a-f]{64}")


def _slot_prompt_sha256(payload: Mapping[str, Any], slot_id: str) -> str:
    slots: list[dict[str, Any]] = payload.get("image_slots") or []
    slot = next((s for s in slots if s.get("id") == slot_id), {})
    return hashlib.sha256(str(slot.get("prompt", "")).encode("utf-8")).hexdigest()


def _is_stale(row: Mapping[str, Any], current: Mapping[str, Any]) -> bool:
    """The proposal was written against another revision or body (#207: list and accept).

    For `image_prompt` the hash is of the slot prompt the chat read, not the body (#211).
    """
    base = (
        _slot_prompt_sha256(current["payload"], row["slot_id"])
        if row.get("kind") == "image_prompt"
        else _body_sha256(current["payload"])
    )
    return bool(row["base_revision"] != current["revision"] or row["base_body_sha256"] != base)


def _proposal_view(row: Mapping[str, Any], current: Mapping[str, Any]) -> dict[str, Any]:
    """A proposal plus `stale`: it was written against an older revision or body."""
    return {k: v for k, v in row.items() if k != "proposed_by"} | {"stale": _is_stale(row, current)}


def _require_latest_revision(conn: psycopg.Connection[Any], draft: dict[str, Any]) -> None:
    latest = db.get_latest_draft_for_brief(
        conn, workspace_id=draft["workspace_id"], brief_id=draft["brief_id"]
    )
    if latest is None or latest["id"] != draft["id"]:
        msg = f"Draft {draft['id']} is not the latest revision; open the latest one"
        raise ValueError(msg)


def _require_draft_row(
    conn: psycopg.Connection[Any], workspace_id: uuid.UUID, draft_id: uuid.UUID
) -> dict[str, Any]:
    current = db.get_draft(conn, workspace_id=workspace_id, draft_id=draft_id)
    if current is None:
        msg = f"Draft {draft_id} not found"
        raise LookupError(msg)
    return current


def _check_proposal_input(params: Mapping[str, Any]) -> None:
    body = params["body_md"]
    if not isinstance(body, str) or not body.strip():
        msg = "A proposal needs the new body text"
        raise ValueError(msg)
    for field, limit in PROPOSAL_FIELD_LIMITS.items():
        if len(params[field] or "") > limit:
            msg = f"{field} is longer than {limit} characters"
            raise ValueError(msg)
    revision = params["base_revision"]
    if isinstance(revision, bool) or not isinstance(revision, int) or revision < 0:
        msg = "base_revision must be 0 or more"
        raise ValueError(msg)
    if not _SHA256_HEX.fullmatch(str(params["base_body_sha256"])):
        msg = "base_body_sha256 must be a SHA-256 hex digest"
        raise ValueError(msg)
    _check_proposal_kind(params)


PROPOSAL_KINDS = ("draft_edit", "image_prompt")
IMAGE_PROMPT_MAX = 4_000  # same cap as the REST image slot route


def _check_proposal_kind(params: Mapping[str, Any]) -> None:
    """An `image_prompt` proposal is a new prompt for one slot, in `body_md` (#211)."""
    kind = params["kind"]
    if kind not in PROPOSAL_KINDS:
        msg = f"Unknown proposal kind '{kind}'. Use one of: {', '.join(PROPOSAL_KINDS)}"
        raise ValueError(msg)
    if (kind == "image_prompt") != (params["slot_id"] is not None):
        msg = "An image_prompt proposal needs a slot_id; a draft edit takes no slot_id"
        raise ValueError(msg)
    if kind == "draft_edit":
        return
    if params["title"] or params["meta_description"]:
        msg = "An image_prompt proposal has no title or meta_description"
        raise ValueError(msg)
    if len(params["body_md"]) > IMAGE_PROMPT_MAX:
        msg = f"An image prompt is longer than {IMAGE_PROMPT_MAX} characters"
        raise ValueError(msg)


def _execute_propose_draft_edit(
    conn: psycopg.Connection[Any], params: dict[str, Any]
) -> dict[str, Any]:
    _check_proposal_input(params)
    body = params["body_md"]
    current = _require_draft_row(conn, params["workspace_id"], params["draft_id"])
    if current["status"] not in db.EDITABLE_DRAFT_STATUSES:  # #207: could never be accepted
        msg = f"Draft in status '{current['status']}' cannot take proposals"
        raise ValueError(msg)
    _require_latest_revision(conn, current)  # #221: accept could never save it
    if params["slot_id"] is not None:
        _find_image_slot(current["payload"], params["slot_id"])
    pending = db.list_pending_ai_proposals(
        conn, workspace_id=params["workspace_id"], draft_id=params["draft_id"]
    )
    if len(pending) >= MAX_PENDING_PROPOSALS:
        msg = (
            f"This draft already has {MAX_PENDING_PROPOSALS} pending proposals: discard some first"
        )
        raise ValueError(msg)
    row = db.insert_ai_proposal(
        conn,
        workspace_id=params["workspace_id"],
        draft_id=params["draft_id"],
        proposed_by=params["user_id"],
        base_revision=params["base_revision"],
        base_body_sha256=params["base_body_sha256"],
        body_md=body,
        title=(params["title"] or "").strip() or None,
        meta_description=(params["meta_description"] or "").strip() or None,
        note=(params["note"] or "").strip() or None,
        kind=params["kind"],
        slot_id=params["slot_id"],
    )
    return _proposal_view(row, current)


@_authorized
def propose_draft_edit(  # noqa: PLR0913
    conn: psycopg.Connection[Any] | None = None,
    *,
    workspace_id: uuid.UUID,
    draft_id: uuid.UUID,
    user_id: uuid.UUID,
    base_revision: int,
    base_body_sha256: str,
    body_md: str,
    title: str | None = None,
    meta_description: str | None = None,
    note: str | None = None,
    kind: str = "draft_edit",
    slot_id: str | None = None,
) -> dict[str, Any]:
    """Store an open-chat proposal; never edits the draft or decides a gate (ADR-047).

    `kind="image_prompt"` stores a new prompt for `slot_id` in `body_md` (#211).
    """
    params = {
        "workspace_id": workspace_id,
        "draft_id": draft_id,
        "user_id": user_id,
        "base_revision": base_revision,
        "base_body_sha256": base_body_sha256,
        "body_md": body_md,
        "title": title,
        "meta_description": meta_description,
        "note": note,
        "kind": kind,
        "slot_id": slot_id,
    }
    if conn is not None:
        return _execute_propose_draft_edit(conn, params)
    with db.get_connection() as managed_conn:
        return _execute_propose_draft_edit(managed_conn, params)


@_authorized
def list_ai_proposals(
    conn: psycopg.Connection[Any] | None = None,
    *,
    workspace_id: uuid.UUID,
    draft_id: uuid.UUID,
    user_id: uuid.UUID,
) -> list[dict[str, Any]]:
    """Pending proposals of a draft, each flagged `stale` against the saved text."""
    del user_id

    def _run(c: psycopg.Connection[Any]) -> list[dict[str, Any]]:
        current = _require_draft_row(c, workspace_id, draft_id)
        rows = db.list_pending_ai_proposals(c, workspace_id=workspace_id, draft_id=draft_id)
        return [_proposal_view(r, current) for r in rows]

    if conn is not None:
        return _run(conn)
    with db.get_connection() as managed_conn:
        return _run(managed_conn)


def _execute_accept_ai_proposal(
    conn: psycopg.Connection[Any], params: dict[str, Any]
) -> dict[str, Any]:
    ids = {k: params[k] for k in ("workspace_id", "draft_id")}
    proposal_id: uuid.UUID = params["proposal_id"]
    with conn.transaction():
        row = db.get_ai_proposal_for_update(conn, proposal_id=proposal_id, **ids)
        if row is None:
            msg = f"Proposal {proposal_id} not found"
            raise LookupError(msg)
        if row["status"] != "pending":
            msg = "This proposal was already decided"
            raise AiProposalConflict(msg)
        # Lock the draft so no save lands between the stale check and the write.
        db.lock_draft(conn, **ids)
        current = _require_draft_row(conn, ids["workspace_id"], ids["draft_id"])
        _require_latest_revision(conn, current)  # #221: discard it, it can never be saved
        if not params["confirm_stale"] and _is_stale(row, current):
            msg = "The draft changed after this proposal was made; confirm to apply it anyway"
            raise AiProposalConflict(msg)
        # The row is locked and pending, so this update always matches.
        db.decide_ai_proposal(
            conn, proposal_id=proposal_id, status="accepted", decided_by=params["user_id"], **ids
        )
        if row["kind"] == "image_prompt":  # #211: a slot edit, under the slot's own rules
            return _execute_update_image_slot(
                conn,
                {
                    **ids,
                    "user_id": params["user_id"],
                    "slot_id": row["slot_id"],
                    "asset_url": None,
                    "alt_text": None,
                    "prompt": row["body_md"],
                    "proposal_id": proposal_id,
                },
            )
        changes = {
            k: row[k] for k in ("title", "meta_description", "body_md") if row.get(k) is not None
        }
        # S4 guard: the UPDATE also refuses if the body is not the one just read (#205: 409).
        return _execute_edit_draft(
            conn,
            {
                **ids,
                "user_id": params["user_id"],
                "changes": changes,
                "proposal_id": proposal_id,
                "expected_body_sha256": _body_sha256(current["payload"]),
            },
        )


@_authorized
def accept_ai_proposal(  # noqa: PLR0913
    conn: psycopg.Connection[Any] | None = None,
    *,
    workspace_id: uuid.UUID,
    draft_id: uuid.UUID,
    user_id: uuid.UUID,
    proposal_id: uuid.UUID,
    confirm_stale: bool = False,
) -> dict[str, Any]:
    """Accept one proposal once, through the inline edit; `draft.edited` names it."""
    params = {
        "workspace_id": workspace_id,
        "draft_id": draft_id,
        "user_id": user_id,
        "proposal_id": proposal_id,
        "confirm_stale": confirm_stale,
    }
    if conn is not None:
        return _execute_accept_ai_proposal(conn, params)
    with db.get_connection() as managed_conn:
        return _execute_accept_ai_proposal(managed_conn, params)


def _execute_discard_ai_proposal(
    conn: psycopg.Connection[Any], params: dict[str, Any]
) -> dict[str, Any]:
    with conn.transaction():
        row = db.get_ai_proposal_for_update(
            conn,
            workspace_id=params["workspace_id"],
            draft_id=params["draft_id"],
            proposal_id=params["proposal_id"],
        )
        if row is None:
            msg = f"Proposal {params['proposal_id']} not found"
            raise LookupError(msg)
        done = db.decide_ai_proposal(
            conn,
            workspace_id=params["workspace_id"],
            draft_id=params["draft_id"],
            proposal_id=params["proposal_id"],
            status="discarded",
            decided_by=params["user_id"],
        )
        if done is None:
            msg = "This proposal was already decided"
            raise AiProposalConflict(msg)
        return {"id": done["id"], "status": done["status"]}


@_authorized
def discard_ai_proposal(
    conn: psycopg.Connection[Any] | None = None,
    *,
    workspace_id: uuid.UUID,
    draft_id: uuid.UUID,
    user_id: uuid.UUID,
    proposal_id: uuid.UUID,
) -> dict[str, Any]:
    """Discard a pending proposal."""
    params = {
        "workspace_id": workspace_id,
        "draft_id": draft_id,
        "user_id": user_id,
        "proposal_id": proposal_id,
    }
    if conn is not None:
        return _execute_discard_ai_proposal(conn, params)
    with db.get_connection() as managed_conn:
        return _execute_discard_ai_proposal(managed_conn, params)


BRIEF_AI_ACTION_KINDS = ("regenerate_brief", "revise_brief")
WRITE_TOKENS_OUT_FALLBACK = 2_400  # a 1,600-word draft, until earlier `write` rows exist


def _execute_get_brief_for_idea(
    conn: psycopg.Connection[Any], params: dict[str, Any]
) -> dict[str, Any]:
    ws_id, opp_id = params["workspace_id"], params["opportunity_id"]
    latest = db.get_latest_brief_for_opportunity(conn, workspace_id=ws_id, opportunity_id=opp_id)
    if latest is None:
        msg = f"No brief for idea {opp_id}"
        raise LookupError(msg)
    draft = db.get_latest_draft_for_brief(conn, workspace_id=ws_id, brief_id=latest["id"])
    usable = config.is_installed_format(latest["payload"].get("format"))
    return {
        "format_choices": [] if usable else config.list_available_format_packs(),
        "brief": {**latest, "research_depth": latest["payload"].get("research_depth")},
        "versions": [
            {
                "id": v["id"],
                "version": v["version"],
                "research_depth": v["payload"].get("research_depth"),
                "created_at": v["created_at"],
            }
            for v in db.list_briefs(conn, workspace_id=ws_id, opportunity_id=opp_id)
        ],
        "draft_id": draft["id"] if draft else None,
    }


@_authorized
def get_brief_for_idea(
    conn: psycopg.Connection[Any] | None = None,
    *,
    workspace_id: uuid.UUID,
    opportunity_id: uuid.UUID,
    user_id: uuid.UUID,
) -> dict[str, Any]:
    """Latest brief of an idea, its versions and its latest draft; any member (M18-06 S9)."""
    del user_id
    params = {"workspace_id": workspace_id, "opportunity_id": opportunity_id}
    if conn is not None:
        return _execute_get_brief_for_idea(conn, params)
    with db.get_connection() as managed_conn:
        return _execute_get_brief_for_idea(managed_conn, params)


def _check_brief_format_choice(kind: str, format_slug: str | None) -> None:
    """A chosen format replaces the stored one only in a regeneration (#329)."""
    if format_slug is None:
        return
    if kind != "regenerate_brief":
        msg = "The format goes only with regenerate_brief"
        raise ValueError(msg)
    config.require_format_pack(format_slug)


def _brief_action_request(params: Mapping[str, Any]) -> tuple[str, str | None, str | None]:
    """Kind, notes and depth the run could use, or the reason it could not (before any call)."""
    kind, depth = params["kind"], params.get("research_depth")
    _check_brief_format_choice(kind, params.get("format_slug"))
    if kind in DRAFT_AI_ACTION_KINDS:
        msg = f"'{kind}' is a draft action: use build_ai_action"
        raise ValueError(msg)
    if kind not in BRIEF_AI_ACTION_KINDS:
        msg = f"Unknown brief AI action '{kind}'. Use one of: {', '.join(BRIEF_AI_ACTION_KINDS)}"
        raise ValueError(msg)
    notes = (params.get("instructions") or "").strip() or None
    if kind == "revise_brief":
        if notes is None:
            msg = "Write the notes for the revision first"
            raise ValueError(msg)
        if depth is not None:
            msg = "The research depth goes only with regenerate_brief"
            raise ValueError(msg)
    elif notes is not None:
        msg = "Notes go only with revise_brief"
        raise ValueError(msg)
    elif depth is not None and depth not in get_args(ResearchDepth):
        msg = f"Research depth must be one of: {', '.join(get_args(ResearchDepth))}"
        raise ValueError(msg)
    return kind, notes, depth


def _latest_approved_brief(
    conn: psycopg.Connection[Any], params: Mapping[str, Any]
) -> dict[str, Any]:
    """The brief a run could still use: the latest version of an idea that is still approved."""
    ws_id = params["workspace_id"]
    row = db.get_brief(conn, workspace_id=ws_id, brief_id=params["brief_id"])
    if row is None:
        msg = f"Brief {params['brief_id']} not found"
        raise LookupError(msg)
    latest = db.get_latest_brief_for_opportunity(
        conn, workspace_id=ws_id, opportunity_id=row["opportunity_id"]
    )
    if latest is None or latest["id"] != row["id"]:
        msg = f"Brief version {row['version']} is not the latest version of this idea"
        raise ValueError(msg)
    opp = db.get_opportunity_context(conn, workspace_id=ws_id, opportunity_id=row["opportunity_id"])
    if (opp or {}).get("status") != "approved":
        msg = "The idea of this brief is no longer approved"
        raise ValueError(msg)
    return row


def _tokens_out_or(
    conn: psycopg.Connection[Any], ws_id: uuid.UUID, stage: str, fallback: int
) -> int:
    median = db.get_median_output_tokens(conn, workspace_id=ws_id, stage=stage)
    return fallback if median is None else median


def _execute_build_brief_ai_action(
    conn: psycopg.Connection[Any], params: dict[str, Any]
) -> dict[str, Any]:
    from engine.strategy.brief import build_brief_action_prompt

    kind, notes, depth = _brief_action_request(params)
    ws_id = params["workspace_id"]
    row = _latest_approved_brief(conn, params)
    stored_format = row["payload"].get("format")
    if params.get("format_slug") and config.is_installed_format(stored_format):
        msg = "The format can be chosen only when the stored one is unknown"
        raise ValueError(msg)
    parts = build_brief_action_prompt(
        conn,
        workspace_id=ws_id,
        brief_row=row,
        revision_findings=[notes] if notes else [],
        format_slug=params.get("format_slug"),
    )
    action = {
        "kind": kind,
        **_ai_action_envelope(
            template_id="brief",
            prompt_version=parts["prompt_version"],
            template=parts["prompt"],
            input_payload=parts["input"],
            output_schema=parts["output_schema"],
        ),
        "brief_id": row["id"],
        "version": row["version"],
        "research_depth": depth,
        "search_costs_included": False,
        "prompt_is_estimate": True,
    }
    stored = json.dumps(row["payload"], ensure_ascii=False)
    action["estimate"] = _ai_action_estimate(
        conn,
        workspace_id=ws_id,
        prompt_text=action["prompt_text"],
        stage="brief",
        tokens_out=_tokens_out_or(
            conn,
            ws_id,
            "brief",
            math.ceil(Decimal(math.ceil(len(stored) / 4)) * Decimal("1.1")),
        ),
    )
    action["budget"] = _monthly_budget_view(conn, ws_id)
    return action


@_authorized
def build_brief_ai_action(  # noqa: PLR0913
    conn: psycopg.Connection[Any] | None = None,
    *,
    workspace_id: uuid.UUID,
    brief_id: uuid.UUID,
    user_id: uuid.UUID,
    kind: str,
    instructions: str | None = None,
    research_depth: str | None = None,
    format_slug: str | None = None,
) -> dict[str, Any]:
    """Preview of a brief AI action: prompt, estimate and budget; no search, no LLM (ADR-047).

    The prompt is an estimate only (`prompt_is_estimate`): it is built from the documents the
    brief cites, while a run searches and reads evidence again. Search API costs of a
    regeneration are not in the estimate (`search_costs_included`).
    """
    del user_id
    params = {
        "workspace_id": workspace_id,
        "brief_id": brief_id,
        "kind": kind,
        "instructions": instructions,
        "research_depth": research_depth,
        "format_slug": format_slug,
    }
    if conn is not None:
        return _execute_build_brief_ai_action(conn, params)
    with db.get_connection() as managed_conn:
        return _execute_build_brief_ai_action(managed_conn, params)


def _execute_run_brief_ai_action(
    conn: psycopg.Connection[Any], params: dict[str, Any]
) -> dict[str, Any]:
    if params["target"] != "integrated":
        msg = "Only the integrated target runs here"
        raise ValueError(msg)
    action = _execute_build_brief_ai_action(conn, params)
    row = db.get_brief(conn, workspace_id=params["workspace_id"], brief_id=params["brief_id"])
    assert row is not None  # noqa: S101 - the build step found it
    _check_ai_action_cost(conn, params, action["estimate"])
    _check_idea_run_cap(
        conn, {**params, "opportunity_id": row["opportunity_id"]}, action["estimate"]
    )
    payload = row["payload"]
    revise = action["kind"] == "revise_brief"
    brief = _execute_generate_brief(
        conn,
        {
            "workspace_id": params["workspace_id"],
            "opportunity_id": row["opportunity_id"],
            "user_id": params["user_id"],
            "offline": params["offline"],
            "llm_adapter": params["llm_adapter"],
            "format_slug": params.get("format_slug") or payload.get("format") or "blog",
            "funnel_stage": payload.get("funnel_stage"),
            "research_depth": payload.get("research_depth") if revise else action["research_depth"],
            "revision_findings": [params["instructions"].strip()] if revise else None,
        },
    )
    return {
        "kind": action["kind"],
        "target": "integrated",
        "brief": brief,
        "estimate": action["estimate"],
    }


@_authorized
def run_brief_ai_action(  # noqa: PLR0913
    conn: psycopg.Connection[Any] | None = None,
    *,
    workspace_id: uuid.UUID,
    brief_id: uuid.UUID,
    user_id: uuid.UUID,
    kind: str,
    target: str,
    instructions: str | None = None,
    research_depth: str | None = None,
    format_slug: str | None = None,
    confirm_unknown_cost: bool = False,
    llm_adapter: LLMPort | None = None,
    offline: bool = False,
) -> dict[str, Any]:
    """Run a brief AI action on the integrated `llm`: a new brief version, old ones stay.

    Refused before any search or call when the brief is not the latest version of an
    approved idea, the notes or depth do not fit the kind, the cost is unknown and not
    confirmed, month spend + 1.5 x the estimate reaches the monthly cap (ADR-016), or the
    idea's run spend + 1.5 x the estimate passes its run cap.
    The result needs no Gate 1 decision: the idea is already approved.
    """
    params = {
        "workspace_id": workspace_id,
        "brief_id": brief_id,
        "user_id": user_id,
        "kind": kind,
        "target": target,
        "instructions": instructions,
        "research_depth": research_depth,
        "format_slug": format_slug,
        "confirm_unknown_cost": confirm_unknown_cost,
        "llm_adapter": llm_adapter,
        "offline": offline,
    }
    if conn is not None:
        return _execute_run_brief_ai_action(conn, params)
    with db.get_connection() as managed_conn:
        return _execute_run_brief_ai_action(managed_conn, params)


def _check_draft_revision_left(
    conn: psycopg.Connection[Any], ws_id: uuid.UUID, brief_row: Mapping[str, Any]
) -> None:
    """Writing counts as a draft revision of the idea; refuse before the writer would."""
    from engine.production import writer as writer_mod

    latest = db.get_latest_draft_for_brief(conn, workspace_id=ws_id, brief_id=brief_row["id"])
    opp_max = db.get_max_draft_revision_for_opportunity(
        conn, workspace_id=ws_id, opportunity_id=brief_row["opportunity_id"]
    )
    next_revision = max(
        0 if latest is None else int(latest["revision"]) + 1, 0 if opp_max is None else opp_max + 1
    )
    if next_revision > writer_mod.MAX_DRAFT_REVISION:
        msg = (
            f"This idea has used all {writer_mod.MAX_DRAFT_REVISION + 1} draft versions; "
            "Write draft would add another"
        )
        raise ValueError(msg)


def _execute_preview_write_draft(
    conn: psycopg.Connection[Any], params: Mapping[str, Any]
) -> dict[str, Any]:
    from engine.production import writer as writer_mod

    ws_id = params["workspace_id"]
    row = _latest_approved_brief(conn, params)
    _check_draft_revision_left(conn, ws_id, row)
    writer_mod.load_stored_format_pack(
        row["payload"].get("format"), opportunity_id=row["opportunity_id"]
    )
    template, _ = writer_mod.get_write_prompt_and_version()
    stored = json.dumps(row["payload"], ensure_ascii=False)
    return {
        "brief_id": row["id"],
        "version": row["version"],
        "estimate": _ai_action_estimate(
            conn,
            workspace_id=ws_id,
            prompt_text=template + stored,
            tokens_out=_tokens_out_or(conn, ws_id, "write", WRITE_TOKENS_OUT_FALLBACK),
        ),
        "budget": _monthly_budget_view(conn, ws_id),
    }


@_authorized
def preview_write_draft(
    conn: psycopg.Connection[Any] | None = None,
    *,
    workspace_id: uuid.UUID,
    brief_id: uuid.UUID,
    user_id: uuid.UUID,
) -> dict[str, Any]:
    """Estimate and budget of writing a draft from the latest brief; no LLM call (M18-06 S9)."""
    del user_id
    params = {"workspace_id": workspace_id, "brief_id": brief_id}
    if conn is not None:
        return _execute_preview_write_draft(conn, params)
    with db.get_connection() as managed_conn:
        return _execute_preview_write_draft(managed_conn, params)


def _execute_write_brief_draft(
    conn: psycopg.Connection[Any], params: dict[str, Any]
) -> dict[str, Any]:
    preview = _execute_preview_write_draft(conn, params)
    _check_ai_action_cost(conn, params, preview["estimate"])
    row = db.get_brief(conn, workspace_id=params["workspace_id"], brief_id=params["brief_id"])
    assert row is not None  # noqa: S101 - the preview found it
    _check_idea_run_cap(
        conn, {**params, "opportunity_id": row["opportunity_id"]}, preview["estimate"]
    )
    return {"draft": _execute_write_draft(conn, params), "estimate": preview["estimate"]}


@_authorized
def write_brief_draft(  # noqa: PLR0913
    conn: psycopg.Connection[Any] | None = None,
    *,
    workspace_id: uuid.UUID,
    brief_id: uuid.UUID,
    user_id: uuid.UUID,
    confirm_unknown_cost: bool = False,
    llm_adapter: LLMPort | None = None,
    offline: bool = False,
) -> dict[str, Any]:
    """Write a draft from the latest brief; the quality check stays a Studio step (M18-06 S9).

    Refused before any call when the brief is not the latest version of an approved idea,
    the idea used all its draft versions, the cost is unknown and not confirmed, or the
    projected cost reaches the monthly cap or the idea's run cap.
    """
    params = {
        "workspace_id": workspace_id,
        "brief_id": brief_id,
        "user_id": user_id,
        "confirm_unknown_cost": confirm_unknown_cost,
        "llm_adapter": llm_adapter,
        "offline": offline,
    }
    if conn is not None:
        return _execute_write_brief_draft(conn, params)
    with db.get_connection() as managed_conn:
        return _execute_write_brief_draft(managed_conn, params)


def _execute_get_draft_brief_ref(
    conn: psycopg.Connection[Any], workspace_id: uuid.UUID, draft_id: uuid.UUID
) -> dict[str, Any]:
    draft = db.get_draft(conn, workspace_id=workspace_id, draft_id=draft_id)
    if draft is None:
        msg = f"Draft {draft_id} not found"
        raise LookupError(msg)
    brief = db.get_brief(conn, workspace_id=workspace_id, brief_id=draft["brief_id"])
    assert brief is not None  # noqa: S101 - a composite FK ties the draft to its brief
    return {"id": brief["id"], "opportunity_id": brief["opportunity_id"]}


@_authorized
def get_draft_brief_ref(
    conn: psycopg.Connection[Any] | None = None,
    *,
    workspace_id: uuid.UUID,
    draft_id: uuid.UUID,
    user_id: uuid.UUID,
) -> dict[str, Any]:
    """The brief a draft came from, so the Studio can open its idea's Brief tab (M18-06 S9)."""
    del user_id
    if conn is not None:
        return _execute_get_draft_brief_ref(conn, workspace_id, draft_id)
    with db.get_connection() as managed_conn:
        return _execute_get_draft_brief_ref(managed_conn, workspace_id, draft_id)


def get_draft(
    conn: psycopg.Connection[Any] | None = None,
    *,
    workspace_id: uuid.UUID,
    draft_id: uuid.UUID,
    user_id: uuid.UUID,
) -> dict[str, Any] | None:
    """Return a draft row by ID visible to a workspace member."""
    if conn is not None:
        require_member(conn, workspace_id=workspace_id, user_id=user_id)
        return db.get_draft(conn, workspace_id=workspace_id, draft_id=draft_id)
    with db.get_connection() as managed_conn:
        require_member(managed_conn, workspace_id=workspace_id, user_id=user_id)
        return db.get_draft(managed_conn, workspace_id=workspace_id, draft_id=draft_id)


def get_latest_draft(
    conn: psycopg.Connection[Any] | None = None,
    *,
    workspace_id: uuid.UUID,
    brief_id: uuid.UUID,
    user_id: uuid.UUID,
) -> dict[str, Any] | None:
    """Return the latest draft revision for a brief visible to a workspace member."""
    if conn is not None:
        require_member(conn, workspace_id=workspace_id, user_id=user_id)
        return db.get_latest_draft_for_brief(conn, workspace_id=workspace_id, brief_id=brief_id)
    with db.get_connection() as managed_conn:
        require_member(managed_conn, workspace_id=workspace_id, user_id=user_id)
        return db.get_latest_draft_for_brief(
            managed_conn, workspace_id=workspace_id, brief_id=brief_id
        )


def list_drafts(
    conn: psycopg.Connection[Any] | None = None,
    *,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
    brief_id: uuid.UUID | None = None,
) -> list[dict[str, Any]]:
    """List draft revisions for a workspace (or single brief), verifying membership."""
    if conn is not None:
        require_member(conn, workspace_id=workspace_id, user_id=user_id)
        return db.list_drafts(conn, workspace_id=workspace_id, brief_id=brief_id)
    with db.get_connection() as managed_conn:
        require_member(managed_conn, workspace_id=workspace_id, user_id=user_id)
        return db.list_drafts(managed_conn, workspace_id=workspace_id, brief_id=brief_id)


def list_draft_claims(
    conn: psycopg.Connection[Any] | None = None,
    *,
    workspace_id: uuid.UUID,
    draft_id: uuid.UUID,
    user_id: uuid.UUID,
) -> list[dict[str, Any]]:
    """List persisted draft_claims with source document metadata, verifying membership."""
    if conn is not None:
        require_member(conn, workspace_id=workspace_id, user_id=user_id)
        return db.list_draft_claims(conn, workspace_id=workspace_id, draft_id=draft_id)
    with db.get_connection() as managed_conn:
        require_member(managed_conn, workspace_id=workspace_id, user_id=user_id)
        return db.list_draft_claims(managed_conn, workspace_id=workspace_id, draft_id=draft_id)


def _execute_evaluate_draft(
    conn: psycopg.Connection[Any],
    params: dict[str, Any],
) -> dict[str, Any]:
    from engine.quality import EvalExecutionSpec, evaluate_persisted_draft

    ws_id: uuid.UUID = params["workspace_id"]
    user_id: uuid.UUID = params["user_id"]
    require_member(conn, workspace_id=ws_id, user_id=user_id)
    spec = EvalExecutionSpec(
        workspace_id=ws_id,
        draft_id=params["draft_id"],
        offline=bool(params.get("offline", False)),
        llm_adapter=params.get("llm_adapter"),
        llm_evaluator=params.get("llm_evaluator"),
        model=params.get("model"),
        actor_user_id=user_id,
        options=params.get("options"),
        deterministic_only=bool(params.get("deterministic_only", False)),
        serp_adapters=lambda run_id: _resolve_serp_adapters(conn, ws_id, run_id, params),
    )
    return evaluate_persisted_draft(conn, spec)


def _resolve_serp_adapters(
    conn: psycopg.Connection[Any],
    ws_id: uuid.UUID,
    run_id: uuid.UUID,
    params: dict[str, Any],
) -> tuple[Any, Any]:
    """Workspace search and extractor plugins for the review SERP digest; None when absent."""
    from engine import pipeline

    ns, ext = (
        pipeline._resolve_port_adapter(
            conn,
            workspace_id=ws_id,
            run_id=run_id,
            port=port,
            explicit=params.get(f"{port}_adapter"),
            offline=params.get("offline"),
            fallback_factory=lambda: None,
            required_in_live=False,
        )
        for port in ("news_search", "extractor")
    )
    return ns, ext


@_authorized
def evaluate_draft(  # noqa: PLR0913
    conn: psycopg.Connection[Any] | None = None,
    *,
    workspace_id: uuid.UUID,
    draft_id: uuid.UUID,
    user_id: uuid.UUID,
    offline: bool = False,
    llm_adapter: LLMPort | None = None,
    llm_evaluator: Any = None,
    model: str | None = None,
    options: Any = None,
    deterministic_only: bool = False,
) -> dict[str, Any]:
    """Run deterministic and LLM rubric evaluation on a draft revision (F14 AC1-AC2, AC6)."""
    params = {
        "workspace_id": workspace_id,
        "draft_id": draft_id,
        "user_id": user_id,
        "offline": offline,
        "llm_adapter": llm_adapter,
        "llm_evaluator": llm_evaluator,
        "model": model,
        "options": options,
        "deterministic_only": deterministic_only,
    }
    if conn is not None:
        return _execute_evaluate_draft(conn, params)
    with db.get_connection() as managed_conn:
        return _execute_evaluate_draft(managed_conn, params)


def _execute_evaluate_and_route(
    conn: psycopg.Connection[Any],
    params: dict[str, Any],
) -> dict[str, Any]:
    ws_id: uuid.UUID = params["workspace_id"]
    user_id: uuid.UUID = params["user_id"]
    require_member(conn, workspace_id=ws_id, user_id=user_id)

    current_draft_id: uuid.UUID = params["draft_id"]
    history: list[dict[str, Any]] = []
    while True:
        outcome = _execute_evaluate_draft(conn, {**params, "draft_id": current_draft_id})
        history.append(outcome)
        route = outcome["route"]
        if route in {"pass", "research"} or outcome["surfaced_to_owner"]:
            final_verdict = "REJECT" if route == "research" else outcome["report"].verdict
            return {
                "verdict": final_verdict,
                "status": outcome["draft"]["status"],
                "final_draft_id": current_draft_id,
                "report": outcome["report"],
                "quality_report": outcome["quality_report"],
                "surfaced_to_owner": outcome["surfaced_to_owner"],
                "topic_returned_to_pool": outcome["topic_returned_to_pool"],
                "history": history,
            }

        ctx = outcome["context"]
        finding_dicts = [f.model_dump(mode="json") for f in outcome["report"].findings]
        if route == "brief":
            next_brief = _execute_revise_brief(
                conn,
                {
                    **params,
                    "opportunity_id": uuid.UUID(str(ctx["opportunity_id"])),
                    "findings": finding_dicts,
                },
            )
            next_draft = _execute_write_draft(
                conn,
                {
                    **params,
                    "brief_id": uuid.UUID(str(next_brief["id"])),
                    "findings": finding_dicts,
                },
            )
        else:
            next_draft = _execute_revise_draft(
                conn,
                {
                    **params,
                    "brief_id": uuid.UUID(str(ctx["brief_id"])),
                    "findings": finding_dicts,
                },
            )
        current_draft_id = uuid.UUID(str(next_draft["id"]))


@_authorized
def evaluate_and_route_draft(  # noqa: PLR0913
    conn: psycopg.Connection[Any] | None = None,
    *,
    workspace_id: uuid.UUID,
    draft_id: uuid.UUID,
    user_id: uuid.UUID,
    offline: bool = False,
    llm_adapter: LLMPort | None = None,
    llm_evaluator: Any = None,
    keyword_provider: KeywordProviderPort | None = None,
    news_search_adapter: NewsSearchPort | None = None,
    extractor_adapter: ExtractorPort | None = None,
    model: str | None = None,
) -> dict[str, Any]:
    """Evaluate draft and execute bounded revision routing (<=2 loops) to brief/write/pool."""
    params = {
        "workspace_id": workspace_id,
        "draft_id": draft_id,
        "user_id": user_id,
        "offline": offline,
        "llm_adapter": llm_adapter,
        "llm_evaluator": llm_evaluator,
        "keyword_provider": keyword_provider,
        "news_search_adapter": news_search_adapter,
        "extractor_adapter": extractor_adapter,
        "model": model,
    }
    if conn is not None:
        return _execute_evaluate_and_route(conn, params)
    with db.get_connection() as managed_conn:
        return _execute_evaluate_and_route(managed_conn, params)


def _execute_produce_and_evaluate_draft(
    conn: psycopg.Connection[Any],
    params: dict[str, Any],
) -> dict[str, Any]:
    written = _execute_write_draft(conn, params)
    return _execute_evaluate_and_route(
        conn,
        {**params, "draft_id": uuid.UUID(str(written["id"]))},
    )


@_authorized
def produce_and_evaluate_draft(  # noqa: PLR0913
    conn: psycopg.Connection[Any] | None = None,
    *,
    workspace_id: uuid.UUID,
    brief_id: uuid.UUID,
    user_id: uuid.UUID,
    offline: bool = False,
    llm_adapter: LLMPort | None = None,
    llm_evaluator: Any = None,
    keyword_provider: KeywordProviderPort | None = None,
    news_search_adapter: NewsSearchPort | None = None,
    extractor_adapter: ExtractorPort | None = None,
    model: str | None = None,
) -> dict[str, Any]:
    """Write a draft from a brief and run bounded quality evaluation routing (F13, F14, F15)."""
    params = {
        "workspace_id": workspace_id,
        "brief_id": brief_id,
        "user_id": user_id,
        "offline": offline,
        "llm_adapter": llm_adapter,
        "llm_evaluator": llm_evaluator,
        "keyword_provider": keyword_provider,
        "news_search_adapter": news_search_adapter,
        "extractor_adapter": extractor_adapter,
        "model": model,
    }
    if conn is not None:
        return _execute_produce_and_evaluate_draft(conn, params)
    with db.get_connection() as managed_conn:
        return _execute_produce_and_evaluate_draft(managed_conn, params)


def _is_surfaced_after_max_revisions(
    *,
    status: str | None,
    revision: int | None,
    quality_verdict: str | None,
) -> bool:
    """Return True only when a draft at revision >= 2 was surfaced despite REVISION verdict."""
    return (
        status == "pass"
        and int(revision or 0) >= 2
        and str(quality_verdict or "").lower() == "revision"
    )


def _ensure_draft_awaiting_approval(
    conn: psycopg.Connection[Any],
    *,
    meta: dict[str, Any],
    actor_user_id: uuid.UUID | None,
) -> None:
    """Emit draft.awaiting_approval idempotently for drafts awaiting Gate 2 review (F15 AC1)."""
    workspace_id = uuid.UUID(str(meta["workspace_id"]))
    draft_id = uuid.UUID(str(meta["draft_id"]))
    existing = db.list_events(
        conn,
        workspace_id=workspace_id,
        event_type="draft.awaiting_approval",
        entity_id=draft_id,
    )
    if existing:
        return
    revision = int(meta["revision"])
    quality_verdict = meta.get("quality_verdict")
    quality_score = meta.get("quality_score")
    verdict_upper = str(quality_verdict or "pass").upper()
    score_val = float(quality_score) if quality_score is not None else None
    surfaced = _is_surfaced_after_max_revisions(
        status="pass",
        revision=revision,
        quality_verdict=quality_verdict,
    )
    events.emit(
        conn,
        workspace_id=workspace_id,
        event_type="draft.awaiting_approval",
        entity_type="draft",
        entity_id=draft_id,
        payload={
            "draft_id": str(draft_id),
            "brief_id": str(meta["brief_id"]),
            "opportunity_id": str(meta["opportunity_id"]),
            "run_id": str(meta["run_id"]),
            "revision": revision,
            "verdict": verdict_upper,
            "score": score_val,
            "surfaced_after_max_revisions": surfaced,
        },
        actor_user_id=actor_user_id,
    )


def _execute_list_draft_reviews(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
    include_decided: bool,
) -> list[dict[str, Any]]:
    require_member(conn, workspace_id=workspace_id, user_id=user_id)
    statuses: tuple[str, ...] = (
        ("pass", "approved", "declined", "published") if include_decided else ("pass",)
    )
    rows = db.list_drafts_for_review(conn, workspace_id=workspace_id, statuses=statuses)
    for row in rows:
        if row["status"] == "pass":
            _ensure_draft_awaiting_approval(
                conn,
                meta={
                    "workspace_id": workspace_id,
                    "draft_id": row["id"],
                    "brief_id": row["brief_id"],
                    "opportunity_id": row["opportunity_id"],
                    "run_id": row["run_id"],
                    "revision": row["revision"],
                    "quality_verdict": row.get("quality_verdict"),
                    "quality_score": row.get("quality_score"),
                },
                actor_user_id=user_id,
            )
        row["surfaced_after_max_revisions"] = _is_surfaced_after_max_revisions(
            status=row.get("status"),
            revision=row.get("revision"),
            quality_verdict=row.get("quality_verdict"),
        )
    return rows


def list_draft_reviews(
    conn: psycopg.Connection[Any] | None = None,
    *,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
    include_decided: bool = True,
) -> list[dict[str, Any]]:
    """List drafts in the Gate 2 review queue and recent decisions (F15 AC1)."""
    if conn is not None:
        return _execute_list_draft_reviews(
            conn,
            workspace_id=workspace_id,
            user_id=user_id,
            include_decided=include_decided,
        )
    with db.get_connection() as managed_conn:
        return _execute_list_draft_reviews(
            managed_conn,
            workspace_id=workspace_id,
            user_id=user_id,
            include_decided=include_decided,
        )


# Cards a Home lane shows: each status returns this many even below the page.
_DRAFT_HEADS = 5


def _execute_list_draft_queue(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
    limit: int,
) -> dict[str, Any]:
    rows = db.list_draft_queue(
        conn, workspace_id=workspace_id, limit=limit, per_status=_DRAFT_HEADS
    )
    # A draft below the page still gets its event: the list is where a missed one is made up.
    for row in rows:
        if row["unannounced"]:
            _ensure_draft_awaiting_approval(
                conn,
                meta={**row, "workspace_id": workspace_id, "draft_id": row["id"]},
                actor_user_id=user_id,
            )
    counts = {str(r["card_status"]): int(r["status_count"]) for r in rows}
    return {
        "items": [r for r in rows if r["position"] <= limit],
        "heads": [
            r for r in rows if r["position"] > limit and r["status_position"] <= _DRAFT_HEADS
        ],
        "total": sum(counts.values()),
        "counts": counts,
    }


@_authorized
def list_draft_queue(
    conn: psycopg.Connection[Any] | None = None,
    *,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
    limit: int = 50,
) -> dict[str, Any]:
    """A page of the Studio draft list: the latest draft of each idea, list fields only."""
    if conn is not None:
        return _execute_list_draft_queue(
            conn, workspace_id=workspace_id, user_id=user_id, limit=limit
        )
    with db.get_connection() as managed_conn:
        return _execute_list_draft_queue(
            managed_conn, workspace_id=workspace_id, user_id=user_id, limit=limit
        )


def _execute_get_draft_review_bundle(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    draft_id: uuid.UUID,
    user_id: uuid.UUID,
) -> dict[str, Any]:
    require_member(conn, workspace_id=workspace_id, user_id=user_id)
    draft_row = db.get_draft(conn, workspace_id=workspace_id, draft_id=draft_id)
    ctx = db.get_draft_evaluation_context(conn, workspace_id=workspace_id, draft_id=draft_id)
    if draft_row is None or ctx is None:
        msg = f"Draft {draft_id} not found"
        raise ValueError(msg)

    opp_id = uuid.UUID(str(ctx["opportunity_id"]))
    run_id = uuid.UUID(str(ctx["run_id"]))
    quality_report = db.get_quality_report(conn, workspace_id=workspace_id, draft_id=draft_id)
    claims = db.list_draft_claims(conn, workspace_id=workspace_id, draft_id=draft_id)
    revision_history = db.list_draft_revision_history_for_opportunity(
        conn, workspace_id=workspace_id, opportunity_id=opp_id
    )
    cost_breakdown = db.get_run_usage_breakdown(conn, workspace_id=workspace_id, run_id=run_id)
    total_run_cost = sum(
        (Decimal(str(item["cost_usd"])) for item in cost_breakdown),
        Decimal("0.000000"),
    )

    if draft_row["status"] == "pass":
        _ensure_draft_awaiting_approval(
            conn,
            meta={
                "workspace_id": workspace_id,
                "draft_id": draft_id,
                "brief_id": ctx["brief_id"],
                "opportunity_id": opp_id,
                "run_id": run_id,
                "revision": draft_row["revision"],
                "quality_verdict": quality_report.get("verdict") if quality_report else None,
                "quality_score": quality_report.get("score") if quality_report else None,
            },
            actor_user_id=user_id,
        )

    publication = db.get_publication_for_draft(conn, workspace_id=workspace_id, draft_id=draft_id)
    publications = db.list_publications_for_draft(
        conn, workspace_id=workspace_id, draft_id=draft_id
    )
    has_publisher = db.get_workspace_integration(conn, workspace_id=workspace_id, port="publisher")
    draft_cost = db.get_entity_usage_cost(
        conn, workspace_id=workspace_id, entity_type="draft", entity_id=draft_id
    )
    surfaced = _is_surfaced_after_max_revisions(
        status=draft_row["status"],
        revision=draft_row["revision"],
        quality_verdict=quality_report.get("verdict") if quality_report else None,
    )
    return {
        "draft": draft_row,
        "context": ctx,
        "claims": claims,
        "quality_report": quality_report,
        "review_report": db.get_review_report(conn, workspace_id=workspace_id, draft_id=draft_id),
        "revision_history": revision_history,
        "cost_breakdown": cost_breakdown,
        "total_run_cost_usd": total_run_cost,
        "draft_cost_usd": draft_cost,
        "surfaced_after_max_revisions": surfaced,
        "publication": publication,
        "publications": publications,
        "has_publisher": has_publisher is not None,
        "has_llm_local": db.get_workspace_integration(
            conn, workspace_id=workspace_id, port="llm_local"
        )
        is not None,
    }


def get_draft_review_bundle(
    conn: psycopg.Connection[Any] | None = None,
    *,
    workspace_id: uuid.UUID,
    draft_id: uuid.UUID,
    user_id: uuid.UUID,
) -> dict[str, Any]:
    """Load complete Gate 2 review bundle (draft, claims+sources, report, history, cost)."""
    if conn is not None:
        return _execute_get_draft_review_bundle(
            conn, workspace_id=workspace_id, draft_id=draft_id, user_id=user_id
        )
    with db.get_connection() as managed_conn:
        return _execute_get_draft_review_bundle(
            managed_conn, workspace_id=workspace_id, draft_id=draft_id, user_id=user_id
        )


def _execute_decide_draft(  # noqa: PLR0913
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    draft_id: uuid.UUID,
    decision: str,
    user_id: uuid.UUID,
    note: str | None = None,
) -> dict[str, Any]:
    norm_decision = _normalize_draft_decision(decision)
    clean_note = note.strip() if isinstance(note, str) and note.strip() else None

    with conn.transaction():
        require_member(conn, workspace_id=workspace_id, user_id=user_id)
        ctx = db.get_draft_evaluation_context(conn, workspace_id=workspace_id, draft_id=draft_id)
        if ctx is None:
            msg = f"Draft {draft_id} not found"
            raise ValueError(msg)

        campaign_id = uuid.UUID(str(ctx["campaign_id"]))
        _validate_topic_approver(
            conn,
            workspace_id=workspace_id,
            user_id=user_id,
            campaign_id=campaign_id,
        )

        current_status = str(ctx.get("status") or "")
        if current_status != "pass":
            msg = f"Draft {draft_id} is in status '{current_status}', expected 'pass'"
            raise ValueError(msg)

        updated = db.decide_draft(
            conn,
            workspace_id=workspace_id,
            draft_id=draft_id,
            decision=norm_decision,
            user_id=user_id,
            decided_at=datetime.now(UTC),
            note=clean_note,
        )
        if updated is None:
            msg = f"Draft {draft_id} could not be updated (concurrent update or status changed)"
            raise ValueError(msg)

        publish_queued = norm_decision == "approved"
        events.emit(
            conn,
            workspace_id=workspace_id,
            event_type="draft.decided",
            entity_type="draft",
            entity_id=draft_id,
            payload={
                "draft_id": str(draft_id),
                "brief_id": str(ctx["brief_id"]),
                "opportunity_id": str(ctx["opportunity_id"]),
                "run_id": str(ctx["run_id"]),
                "campaign_id": str(campaign_id),
                "revision": int(ctx["revision"]),
                "decision": norm_decision,
                "note": clean_note,
                "publish_queued": publish_queued,
            },
            actor_user_id=user_id,
        )

    publication: dict[str, Any] | None = None
    if publish_queued and (
        db.get_workspace_integration(conn, workspace_id=workspace_id, port="publisher") is not None
    ):
        publication = _execute_publish_draft(
            conn,
            {
                "workspace_id": workspace_id,
                "draft_id": draft_id,
                "user_id": user_id,
            },
        )
        updated = db.get_draft(conn, workspace_id=workspace_id, draft_id=draft_id) or updated

    return {**updated, "publish_queued": publish_queued, "publication": publication}


@_authorized
def decide_draft(  # noqa: PLR0913
    conn: psycopg.Connection[Any] | None = None,
    *,
    workspace_id: uuid.UUID,
    draft_id: uuid.UUID,
    decision: str,
    user_id: uuid.UUID,
    note: str | None = None,
) -> dict[str, Any]:
    """Approve or decline an evaluated draft with creator authorization and event (F15)."""
    if conn is not None:
        return _execute_decide_draft(
            conn,
            workspace_id=workspace_id,
            draft_id=draft_id,
            decision=decision,
            user_id=user_id,
            note=note,
        )
    with db.get_connection() as managed_conn:
        return _execute_decide_draft(
            managed_conn,
            workspace_id=workspace_id,
            draft_id=draft_id,
            decision=decision,
            user_id=user_id,
            note=note,
        )


def _is_staging_environment() -> bool:
    env_val = os.environ.get("APP_ENV") or os.environ.get("ENV") or ""
    return env_val.strip().lower() == "staging"


def _resolve_publish_mode(*, requested_mode: str | None, settings_obj: Any) -> str:
    if _is_staging_environment():
        return "draft"
    raw = requested_mode or getattr(settings_obj, "default_mode", "draft")
    return str(raw or "draft").strip().lower()


def _normalize_cta_for_publish(raw_cta: Any) -> dict[str, str]:
    if isinstance(raw_cta, dict):
        return {str(k): str(v) for k, v in raw_cta.items() if v is not None}
    text = str(raw_cta or "").strip()
    return {"text": text} if text else {}


def _normalize_faq_for_publish(raw_faq: Any) -> list[dict[str, str]]:
    if not isinstance(raw_faq, list):
        return []
    return [
        {str(k): str(v) for k, v in item.items() if v is not None}
        for item in raw_faq
        if isinstance(item, dict)
    ]


def _normalize_claims_for_publish(
    claim_rows: list[dict[str, Any]],
    payload_claims: Any,
) -> list[DraftClaim]:
    if claim_rows:
        return [
            DraftClaim(
                text=str(row.get("text") or ""),
                kind=str(row.get("kind") or "analysis"),
                source_id=str(row["document_id"]) if row.get("document_id") is not None else None,
            )
            for row in claim_rows
        ]
    return [
        DraftClaim(
            text=str(item.get("text") or ""),
            kind=str(item.get("kind") or ("fact" if item.get("source_id") else "analysis")),
            source_id=item.get("source_id"),
        )
        for item in (payload_claims or [])
        if isinstance(item, dict)
    ]


def _build_content_draft_for_publish(
    draft_row: dict[str, Any],
    claim_rows: list[dict[str, Any]],
) -> ContentDraft:
    payload = draft_row.get("payload") or {}
    return ContentDraft(
        schema_version=int(payload.get("schema_version") or 1),
        title=str(payload.get("title") or "Untitled Draft"),
        meta_description=str(payload.get("meta_description") or ""),
        slug=str(payload.get("slug") or f"draft-{draft_row['id']}"),
        body_md=str(payload.get("body_md") or ""),
        faq=_normalize_faq_for_publish(payload.get("faq")),
        cta=_normalize_cta_for_publish(payload.get("cta")),
        claims=_normalize_claims_for_publish(claim_rows, payload.get("claims")),
        image_slots=[ImageSlot.model_validate(s) for s in payload.get("image_slots") or []],
    )


def _validate_publish_outcome(raw_result: Any, *, mode: str) -> PublishedContent:
    published = (
        raw_result
        if isinstance(raw_result, PublishedContent)
        else PublishedContent.model_validate(raw_result)
    )
    if published.status == "failed":
        detail = (published.raw or {}).get("error") or "Publisher returned status 'failed'"
        raise PublishError(str(detail))
    raw_meta = published.raw or {}
    if mode == "draft" and (
        raw_meta.get("is_live") is True
        or raw_meta.get("live") is True
        or raw_meta.get("public") is True
    ):
        msg = "Destination reported content live while mode='draft'"
        raise PublishError(msg)
    if mode == "draft" and published.status == "scheduled":
        # It would go live later without a live decision in Macy (#366).
        msg = (
            "The destination scheduled this post to go live, but Macy asked for a draft. "
            f"Cancel the schedule there (post {published.external_id[:100]}). "
            'Change the flow so that it answers "draft" to a draft request, then publish again.'
        )
        raise PublishError(msg)
    return published


def _load_configured_publisher(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    encryption_key: str | list[str] | None,
) -> tuple[str, PublisherPort, Any]:
    row = db.get_workspace_integration(conn, workspace_id=workspace_id, port="publisher")
    plugin_cls, settings_obj = plugin_config(
        conn,
        workspace_id=workspace_id,
        port="publisher",
        encryption_key=encryption_key,
    )
    plugin_name = str(row["plugin"]) if row is not None else "publisher"
    publisher: PublisherPort = plugin_cls(settings_obj)
    return plugin_name, publisher, settings_obj


def _record_failed_publication(
    conn: psycopg.Connection[Any],
    *,
    meta: dict[str, Any],
    error_msg: str,
) -> dict[str, Any]:
    trimmed_error = error_msg.strip()[:1000] or "Publish failed"
    with conn.transaction():
        row = db.upsert_draft_publication(
            conn,
            workspace_id=meta["workspace_id"],
            draft_id=meta["draft_id"],
            destination=meta["destination"],
            mode=meta["mode"],
            status="failed",
            title=meta["title"],
            error=trimmed_error,
            response={"mode": meta["mode"], "error": trimmed_error},
        )
    # The stored row may still say published: this call failed.
    return {**row, "status": "failed", "mode": meta["mode"]}


def _publication_dates(
    published: PublishedContent, existing: dict[str, Any] | None
) -> tuple[datetime | None, datetime | None]:
    """The stored (published_at, scheduled_at) of an answer; None keeps the stored date (#354)."""
    if published.status != "published":
        # The post is not live, so its date is the send; `scheduled` answers the go-live time.
        planned = published.published_at if published.status == "scheduled" else None
        return datetime.now(UTC), planned
    if published.published_at is None and existing is not None and existing["mode"] == "draft":
        return datetime.now(UTC), None  # the stored date is the send of the draft
    return published.published_at, None


def _record_successful_publication(
    conn: psycopg.Connection[Any],
    *,
    meta: dict[str, Any],
    published: PublishedContent,
) -> dict[str, Any]:
    workspace_id: uuid.UUID = meta["workspace_id"]
    draft_id: uuid.UUID = meta["draft_id"]
    destination: str = meta["destination"]
    ctx: dict[str, Any] = meta["ctx"]
    requested_mode: str = meta["mode"]
    # `draft` or `scheduled`: the post exists but is not live (#354).
    stored_mode = requested_mode if published.status == "published" else "draft"
    shown_url = published.url and safe_http.without_credentials(published.url)

    with conn.transaction():
        existing_pub = db.get_publication_for_draft(
            conn, workspace_id=workspace_id, draft_id=draft_id, destination=destination
        )
        published_at, scheduled_at = _publication_dates(published, existing_pub)
        # An answer without an address says nothing about the link that is stored.
        old_url = existing_pub["url"] if existing_pub else None
        stored_url = shown_url or (old_url and safe_http.without_credentials(old_url))
        pub_row = db.upsert_draft_publication(
            conn,
            workspace_id=workspace_id,
            draft_id=draft_id,
            destination=destination,
            mode=stored_mode,
            status="published",
            title=meta["title"],
            external_id=published.external_id,
            url=None if stored_url == "hidden address" else stored_url,
            published_at=published_at,
            scheduled_at=scheduled_at,
            error=None,
            response=published.raw,
        )
        db.mark_draft_published(conn, workspace_id=workspace_id, draft_id=draft_id)
        if (
            existing_pub is not None
            and existing_pub.get("status") == "published"
            and (existing_pub.get("mode"), requested_mode) != (stored_mode, stored_mode)
        ):
            # Taking a published article live (or back) is a decision; keep who made it, also
            # when the destination did not follow it.
            events.emit(
                conn,
                workspace_id=workspace_id,
                event_type="publication.mode_changed",
                entity_type="draft",
                entity_id=draft_id,
                payload={
                    "draft_id": str(draft_id),
                    "destination": destination,
                    "from_mode": existing_pub.get("mode"),
                    "to_mode": stored_mode,
                    "requested_mode": requested_mode,
                    "status": published.status,
                },
                actor_user_id=meta["user_id"],
            )
        if existing_pub is None or existing_pub.get("status") != "published":
            events.emit(
                conn,
                workspace_id=workspace_id,
                event_type="article.published",
                entity_type="draft",
                entity_id=draft_id,
                payload={
                    "draft_id": str(draft_id),
                    "brief_id": str(ctx["brief_id"]),
                    "opportunity_id": str(ctx["opportunity_id"]),
                    "run_id": str(ctx["run_id"]),
                    "campaign_id": str(meta["campaign_id"]),
                    "destination": destination,
                    "mode": stored_mode,
                    "requested_mode": requested_mode,
                    "external_id": published.external_id,
                    "url": shown_url,
                    "status": published.status,
                },
                actor_user_id=meta["user_id"],
            )
    return pub_row


def _execute_publish_draft(
    conn: psycopg.Connection[Any],
    params: dict[str, Any],
) -> dict[str, Any]:
    workspace_id: uuid.UUID = params["workspace_id"]
    draft_id: uuid.UUID = params["draft_id"]
    user_id: uuid.UUID = params["user_id"]

    require_member(conn, workspace_id=workspace_id, user_id=user_id)
    ctx = db.get_draft_evaluation_context(conn, workspace_id=workspace_id, draft_id=draft_id)
    draft_row = db.get_draft(conn, workspace_id=workspace_id, draft_id=draft_id)
    if draft_row is None or ctx is None:
        msg = f"Draft {draft_id} not found"
        raise ValueError(msg)

    campaign_id = uuid.UUID(str(ctx["campaign_id"]))
    _validate_topic_approver(
        conn,
        workspace_id=workspace_id,
        user_id=user_id,
        campaign_id=campaign_id,
    )

    current_status = str(draft_row.get("status") or "")
    if current_status not in ("approved", "published"):
        msg = (
            f"Draft {draft_id} is in status '{current_status}', expected 'approved' or 'published'"
        )
        raise ValueError(msg)

    plugin_name, publisher, settings_obj = _load_configured_publisher(
        conn, workspace_id=workspace_id, encryption_key=params.get("encryption_key")
    )
    destination = str(params.get("destination") or plugin_name).strip() or plugin_name
    mode = _resolve_publish_mode(requested_mode=params.get("mode"), settings_obj=settings_obj)
    claim_rows = db.list_draft_claims(conn, workspace_id=workspace_id, draft_id=draft_id)
    content_draft = _build_content_draft_for_publish(draft_row, claim_rows)
    from engine.production import schema as schema_mod

    locale = str(ctx.get("campaign_locale") or "pt-BR")
    # JSON-LD only carries `image` from a delivered hero (ADR-048); other drafts publish without it.
    has_hero = any(s.purpose == "hero" and s.asset_url for s in content_draft.image_slots)
    request = PublishRequest(
        draft_id=draft_id,
        draft=content_draft,
        locale=locale,
        destination=destination,
        mode=mode,
        scheduled_at=params.get("scheduled_at"),
        schema_json_ld=(
            schema_mod.generate_schema(
                "Article",
                draft=content_draft,
                brand={"name": db.get_workspace(conn, workspace_id=workspace_id)["name"]},  # type: ignore[index]
                locale=locale,
            )
            if has_hero
            else None
        ),
    )
    meta: dict[str, Any] = {
        "workspace_id": workspace_id,
        "draft_id": draft_id,
        "destination": destination,
        "mode": mode,
        "title": content_draft.title,
        "user_id": user_id,
        "ctx": ctx,
        "campaign_id": campaign_id,
    }

    try:
        raw_result = publisher.publish(request)
        published = _validate_publish_outcome(raw_result, mode=mode)
    except (PublishError, safe_http.SafeHTTPError, ValueError, OSError, RuntimeError) as exc:
        return _record_failed_publication(conn, meta=meta, error_msg=str(exc))

    return _record_successful_publication(conn, meta=meta, published=published)


@_authorized
def publish_draft(  # noqa: PLR0913
    conn: psycopg.Connection[Any] | None = None,
    *,
    workspace_id: uuid.UUID,
    draft_id: uuid.UUID,
    user_id: uuid.UUID,
    mode: str | None = None,
    destination: str | None = None,
    scheduled_at: datetime | None = None,
    encryption_key: str | list[str] | None = None,
) -> dict[str, Any]:
    """Publish an approved or previously published draft through the Publisher port (F16)."""
    params = {
        "workspace_id": workspace_id,
        "draft_id": draft_id,
        "user_id": user_id,
        "mode": mode,
        "destination": destination,
        "scheduled_at": scheduled_at,
        "encryption_key": encryption_key,
    }
    if conn is not None:
        return _execute_publish_draft(conn, params)
    with db.get_connection() as managed_conn:
        return _execute_publish_draft(managed_conn, params)


@_authorized
def retry_publication(  # noqa: PLR0913
    conn: psycopg.Connection[Any] | None = None,
    *,
    workspace_id: uuid.UUID,
    draft_id: uuid.UUID,
    user_id: uuid.UUID,
    destination: str | None = None,
    encryption_key: str | list[str] | None = None,
) -> dict[str, Any]:
    """Retry publishing an approved or failed draft idempotently (F16 AC2, AC4)."""
    return publish_draft(
        conn,
        workspace_id=workspace_id,
        draft_id=draft_id,
        user_id=user_id,
        destination=destination,
        encryption_key=encryption_key,
    )


def save_subscription(  # noqa: PLR0913
    conn: psycopg.Connection[Any] | None = None,
    *,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
    url: str,
    event_types: list[str],
    enabled: bool = True,
    subscription_id: uuid.UUID | None = None,
    encryption_key: str | list[str] | None = None,
    is_production: bool | None = None,
) -> dict[str, Any]:
    """Validate, encrypt secret, and save a webhook subscription (F06 AC1, AC5, AC7)."""
    params = {
        "workspace_id": workspace_id,
        "user_id": user_id,
        "url": url,
        "event_types": event_types,
        "enabled": enabled,
        "subscription_id": subscription_id,
        "encryption_key": encryption_key,
        "is_production": is_production,
    }
    if conn is not None:
        return _execute_save_subscription(conn, params)
    with db.get_connection() as managed_conn:
        return _execute_save_subscription(managed_conn, params)


def _webhook_snapshot(row: dict[str, Any] | None) -> dict[str, Any] | None:
    if row is None:
        return None
    return {
        "id": str(row["id"]),
        "url": safe_http.origin_only(str(row["url"])),
        "event_types": list(row["event_types"]),
        "enabled": bool(row["enabled"]),
    }


def _emit_webhook_event(  # noqa: PLR0913
    conn: psycopg.Connection[Any],
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
    subscription_id: uuid.UUID,
    before: dict[str, Any] | None,
    after: dict[str, Any] | None,
) -> None:
    """Audit a webhook write; the payload never holds the secret or the URL path."""
    url_changed = before is None or after is None or before["url"] != after["url"]
    events.emit(
        conn,
        workspace_id=workspace_id,
        event_type="settings.changed",
        entity_type="webhook",
        entity_id=subscription_id,
        payload={
            "before": _webhook_snapshot(before),
            "after": _webhook_snapshot(after),
            "url_changed": url_changed,
        },
        actor_user_id=user_id,
    )


def _delete_subscription_audited(
    conn: psycopg.Connection[Any],
    workspace_id: uuid.UUID,
    subscription_id: uuid.UUID,
    user_id: uuid.UUID,
) -> bool:
    with conn.transaction():
        db.lock_webhook_subscription_for_delete(
            conn, workspace_id=workspace_id, subscription_id=subscription_id
        )
        before = db.get_webhook_subscription(
            conn, workspace_id=workspace_id, subscription_id=subscription_id, for_update=True
        )
        deleted = db.delete_webhook_subscription(
            conn, workspace_id=workspace_id, subscription_id=subscription_id
        )
        if deleted:
            _emit_webhook_event(conn, workspace_id, user_id, subscription_id, before, None)
    return deleted


def _execute_save_subscription(
    conn: psycopg.Connection[Any],
    params: dict[str, Any],
) -> dict[str, Any]:
    workspace_id: uuid.UUID = params["workspace_id"]
    user_id: uuid.UUID = params["user_id"]
    url: str = str(params["url"]).strip()
    event_types: list[str] = list(params["event_types"])
    enabled: bool = bool(params["enabled"])
    subscription_id: uuid.UUID | None = params["subscription_id"]
    encryption_key: str | list[str] | None = params["encryption_key"]
    is_production: bool | None = params["is_production"]

    role = require_member(conn, workspace_id=workspace_id, user_id=user_id)
    if normalize_workspace_role(role) != "admin":
        msg = f"User {user_id} must have the admin role to manage webhooks"
        raise PermissionError(msg)

    if not url:
        msg = "Webhook URL cannot be empty"
        raise ValueError(msg)

    safe_http.validate_safe_url(url, is_production=is_production)

    if not event_types:
        msg = "Webhook subscription must include at least one event type"
        raise ValueError(msg)

    if subscription_id is not None:
        with conn.transaction():
            before = db.get_webhook_subscription(
                conn, workspace_id=workspace_id, subscription_id=subscription_id, for_update=True
            )
            updated = db.update_webhook_subscription(
                conn,
                workspace_id=workspace_id,
                subscription_id=subscription_id,
                url=url,
                event_types=event_types,
                enabled=enabled,
            )
            if updated is None:
                msg = f"Webhook subscription {subscription_id} not found"
                raise ValueError(msg)
            _emit_webhook_event(conn, workspace_id, user_id, subscription_id, before, updated)
        return {**updated, "secret": None}

    token_bytes = secrets.token_bytes(24)
    secret_token = "whsec_" + base64.b64encode(token_bytes).decode("ascii")

    keys = _resolve_keys(encryption_key)
    mf = _get_fernet_instance(keys)
    encrypted_secret = mf.encrypt(secret_token.encode("utf-8"))

    with conn.transaction():
        created = db.create_webhook_subscription(
            conn,
            workspace_id=workspace_id,
            url=url,
            event_types=event_types,
            secret=encrypted_secret,
            created_by=user_id,
            enabled=enabled,
        )
        _emit_webhook_event(conn, workspace_id, user_id, created["id"], None, created)
    return {**created, "secret": secret_token}


def list_subscriptions(
    conn: psycopg.Connection[Any] | None = None,
    *,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
) -> list[dict[str, Any]]:
    """List webhook subscriptions for workspace with secrets omitted."""
    if conn is not None:
        require_member(conn, workspace_id=workspace_id, user_id=user_id)
        return db.list_webhook_subscriptions(conn, workspace_id=workspace_id)
    with db.get_connection() as managed_conn:
        require_member(managed_conn, workspace_id=workspace_id, user_id=user_id)
        return db.list_webhook_subscriptions(managed_conn, workspace_id=workspace_id)


def delete_subscription(
    conn: psycopg.Connection[Any] | None = None,
    *,
    workspace_id: uuid.UUID,
    subscription_id: uuid.UUID,
    user_id: uuid.UUID,
) -> bool:
    """Delete a webhook subscription and its delivery history."""
    if conn is not None:
        role = require_member(conn, workspace_id=workspace_id, user_id=user_id)
        if normalize_workspace_role(role) != "admin":
            msg = f"User {user_id} must have the admin role to delete webhooks"
            raise PermissionError(msg)
        return _delete_subscription_audited(conn, workspace_id, subscription_id, user_id)
    with db.get_connection() as managed_conn:
        role = require_member(managed_conn, workspace_id=workspace_id, user_id=user_id)
        if normalize_workspace_role(role) != "admin":
            msg = f"User {user_id} must have the admin role to delete webhooks"
            raise PermissionError(msg)
        return _delete_subscription_audited(managed_conn, workspace_id, subscription_id, user_id)


def list_deliveries(
    conn: psycopg.Connection[Any] | None = None,
    *,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
    limit: int = 50,
    subscription_id: uuid.UUID | None = None,
) -> list[dict[str, Any]]:
    """List webhook deliveries with joined subscription URL and event metadata."""
    if conn is not None:
        require_member(conn, workspace_id=workspace_id, user_id=user_id)
        return db.list_webhook_deliveries(
            conn, workspace_id=workspace_id, limit=limit, subscription_id=subscription_id
        )
    with db.get_connection() as managed_conn:
        require_member(managed_conn, workspace_id=workspace_id, user_id=user_id)
        return db.list_webhook_deliveries(
            managed_conn, workspace_id=workspace_id, limit=limit, subscription_id=subscription_id
        )


def resend(  # noqa: PLR0913
    conn: psycopg.Connection[Any] | None = None,
    *,
    workspace_id: uuid.UUID,
    subscription_id: uuid.UUID,
    event_id: uuid.UUID,
    user_id: uuid.UUID,
    execute_immediately: bool = False,
    encryption_key: str | list[str] | None = None,
    timeout: float = 10.0,
    is_production: bool | None = None,
) -> dict[str, Any]:
    """Reset a delivery to pending status and optionally execute immediately (F06 AC4)."""
    params = {
        "workspace_id": workspace_id,
        "subscription_id": subscription_id,
        "event_id": event_id,
        "user_id": user_id,
        "execute_immediately": execute_immediately,
        "encryption_key": encryption_key,
        "timeout": timeout,
        "is_production": is_production,
    }
    if conn is not None:
        return _execute_resend(conn, params)
    with db.get_connection() as managed_conn:
        return _execute_resend(managed_conn, params)


def _execute_resend(
    conn: psycopg.Connection[Any],
    params: dict[str, Any],
) -> dict[str, Any]:
    workspace_id: uuid.UUID = params["workspace_id"]
    subscription_id: uuid.UUID = params["subscription_id"]
    event_id: uuid.UUID = params["event_id"]
    user_id: uuid.UUID = params["user_id"]
    execute_immediately: bool = params["execute_immediately"]
    encryption_key: str | list[str] | None = params["encryption_key"]
    timeout: float = params["timeout"]
    is_production: bool | None = params["is_production"]

    role = require_member(conn, workspace_id=workspace_id, user_id=user_id)
    if normalize_workspace_role(role) != "admin":
        msg = f"User {user_id} must have the admin role to re-send webhooks"
        raise PermissionError(msg)

    reset_row = db.reset_webhook_delivery_for_resend(
        conn,
        workspace_id=workspace_id,
        subscription_id=subscription_id,
        event_id=event_id,
    )
    if reset_row is None:
        msg = f"Delivery {subscription_id}/{event_id} not found"
        raise ValueError(msg)

    if not execute_immediately:
        return reset_row

    delivery_item = db.get_webhook_delivery(
        conn,
        workspace_id=workspace_id,
        subscription_id=subscription_id,
        event_id=event_id,
    )
    if delivery_item is None:
        return reset_row

    return webhooks.deliver_single_delivery(
        conn,
        delivery_item,
        encryption_key=encryption_key,
        timeout=timeout,
        is_production=is_production,
    )


def deliver_webhooks(  # noqa: PLR0913
    conn: psycopg.Connection[Any] | None = None,
    *,
    workspace_id: uuid.UUID | None = None,
    batch_size: int = 10,
    encryption_key: str | list[str] | None = None,
    timeout: float = 10.0,
    is_production: bool | None = None,
) -> list[dict[str, Any]]:
    """Dispatch due pending/retrying webhook deliveries (F06 AC2, AC3)."""
    return webhooks.deliver_due(
        conn=conn,
        workspace_id=workspace_id,
        batch_size=batch_size,
        encryption_key=encryption_key,
        timeout=timeout,
        is_production=is_production,
    )


@_authorized
def import_sitemap(  # noqa: PLR0913
    conn: psycopg.Connection[Any] | None = None,
    *,
    workspace_id: uuid.UUID,
    sitemap_url: str,
    user_id: uuid.UUID,
    fetch_titles: bool = False,
    timeout: float = 10.0,
    is_production: bool | None = None,
) -> dict[str, Any]:
    """Import articles from a sitemap URL into workspace publications (F08 AC3)."""
    params = {
        "workspace_id": workspace_id,
        "sitemap_url": sitemap_url,
        "user_id": user_id,
        "fetch_titles": fetch_titles,
        "timeout": timeout,
        "is_production": is_production,
    }
    if conn is not None:
        return _execute_import_sitemap(conn, params)
    # @_authorized checked the role; fetch (up to DEADLINE_SECONDS) before holding a connection.
    params["articles"] = _fetch_sitemap(params)
    with db.get_connection() as managed_conn:
        return _execute_import_sitemap(managed_conn, params)


def _fetch_sitemap(params: dict[str, Any]) -> list[dict[str, Any]]:
    sitemap_url = str(params["sitemap_url"]).strip()
    if not sitemap_url:
        msg = "Sitemap URL cannot be empty"
        raise ValueError(msg)
    return sitemap.fetch_sitemap_articles(
        sitemap_url,
        timeout=float(params["timeout"]),
        is_production=params["is_production"],
        fetch_titles=bool(params["fetch_titles"]),
    )


@_authorized
def list_publications(
    conn: psycopg.Connection[Any] | None = None,
    *,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
) -> list[dict[str, Any]]:
    """List the workspace's published posts, newest first (F08 AC3, M18-06 S13)."""
    if conn is not None:
        return db.list_publications(conn, workspace_id=workspace_id)
    with db.get_connection() as managed_conn:
        return db.list_publications(managed_conn, workspace_id=workspace_id)


def _execute_import_sitemap(
    conn: psycopg.Connection[Any],
    params: dict[str, Any],
) -> dict[str, Any]:
    workspace_id: uuid.UUID = params["workspace_id"]
    user_id: uuid.UUID = params["user_id"]

    role = require_member(conn, workspace_id=workspace_id, user_id=user_id)
    if normalize_workspace_role(role) != "admin":
        msg = f"User {user_id} must have the admin role to import sitemaps"
        raise PermissionError(msg)

    articles = params["articles"] if "articles" in params else _fetch_sitemap(params)

    inserted_count = 0
    updated_count = 0
    skipped_count = 0
    with conn.transaction():
        for art in articles:
            res = db.create_publication(
                conn,
                workspace_id=workspace_id,
                url=art["url"],
                title=art["title"],
                published_at=art["published_at"],
                mode="live",
                status="published",
                destination="sitemap",
                response=art.get("raw"),
            )
            if res.get("skipped"):
                skipped_count += 1
            elif res.get("is_new"):
                inserted_count += 1
            else:
                updated_count += 1
        result = {
            "total": len(articles),
            "inserted": inserted_count,
            "updated": updated_count,
            "skipped": skipped_count,
        }
        site = safe_http.origin_only(str(params["sitemap_url"]).strip())
        events.emit(
            conn,
            workspace_id=workspace_id,
            event_type="settings.changed",
            entity_type="sitemap_import",
            entity_id=uuid.uuid5(workspace_id, "sitemap_import"),
            payload={"before": None, "after": {"sitemap_url": site, **result}},
            actor_user_id=user_id,
        )
    return result


DEFAULT_RETENTION_DATABASE_URL = (
    "postgres://retention:retention_secret@localhost:5432/macy?sslmode=disable"
)


def get_retention_connection(database_url: str | None = None) -> psycopg.Connection[Any]:
    """Open a database connection for the least-privilege `retention` role."""
    url = (
        database_url
        or os.environ.get("RETENTION_DATABASE_URL")
        or os.environ.get("DATABASE_URL")
        or DEFAULT_RETENTION_DATABASE_URL
    )
    return db.get_connection(url)


def purge_expired_data(
    conn: psycopg.Connection[Any] | None = None,
    *,
    now: datetime | None = None,
    workspace_id: uuid.UUID | None = None,
) -> dict[str, int]:
    """Execute data retention purge under the `retention` role (F20 AC7, ADR-024)."""
    ref_now = now if now is not None else datetime.now(UTC)
    if ref_now.tzinfo is None:
        ref_now = ref_now.replace(tzinfo=UTC)

    if conn is not None:
        return _execute_purge_expired_data(conn, now=ref_now, workspace_id=workspace_id)
    with get_retention_connection() as managed_conn:
        return _execute_purge_expired_data(managed_conn, now=ref_now, workspace_id=workspace_id)


def _execute_purge_expired_data(
    conn: psycopg.Connection[Any],
    *,
    now: datetime,
    workspace_id: uuid.UUID | None,
) -> dict[str, int]:
    role = db.get_current_db_role(conn)
    if role != "retention":
        msg = f"Purge job must run as database role 'retention' (current role: '{role}')"
        raise PermissionError(msg)
    return db.purge_expired_data(conn, now=now, workspace_id=workspace_id)


def anonymise_user(
    conn: psycopg.Connection[Any] | None = None,
    *,
    email: str,
) -> dict[str, Any]:
    """Anonymise a user's personal data (LGPD Art. 18) while keeping opaque event IDs (F20 AC8)."""
    clean_email = email.strip().lower()
    if not clean_email:
        msg = "User email must not be empty"
        raise ValueError(msg)

    if conn is not None:
        return _execute_anonymise_user(conn, email=clean_email)
    with db.get_connection() as managed_conn:
        return _execute_anonymise_user(managed_conn, email=clean_email)


def _execute_anonymise_user(
    conn: psycopg.Connection[Any],
    *,
    email: str,
) -> dict[str, Any]:
    user = db.get_user_by_email(conn, email=email)
    if user is None:
        msg = f"User with email '{email}' not found"
        raise ValueError(msg)
    user_id = uuid.UUID(str(user["user_id"]))
    return db.anonymise_user_record(conn, user_id=user_id)


PILOT_ARTICLE_COST_TARGET_USD = Decimal("5.00")


def cost_summary(
    conn: psycopg.Connection[Any] | None = None,
    *,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
    campaign_id: uuid.UUID | None = None,
    reference_date: datetime | None = None,
) -> dict[str, Any]:
    """Return spend-to-date vs caps, cost per run, and cost per published article (F17 AC5, AC6)."""
    if conn is not None:
        return _execute_cost_summary(
            conn,
            workspace_id=workspace_id,
            user_id=user_id,
            campaign_id=campaign_id,
            reference_date=reference_date,
        )
    with db.get_connection() as managed_conn:
        return _execute_cost_summary(
            managed_conn,
            workspace_id=workspace_id,
            user_id=user_id,
            campaign_id=campaign_id,
            reference_date=reference_date,
        )


def _resolve_cost_summary_campaign(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    campaign_id: uuid.UUID | None,
) -> dict[str, Any] | None:
    if campaign_id is not None:
        return db.get_campaign(conn, workspace_id=workspace_id, campaign_id=campaign_id)
    campaigns = db.list_campaigns(conn, workspace_id=workspace_id)
    return campaigns[0] if campaigns else None


def _build_published_articles_with_costs(
    raw_articles: list[dict[str, Any]],
    runs_by_id: dict[uuid.UUID, dict[str, Any]],
) -> list[dict[str, Any]]:
    published_articles: list[dict[str, Any]] = []
    for art in raw_articles:
        art_run_id = uuid.UUID(str(art["run_id"]))
        run_info = runs_by_id.get(art_run_id)
        if run_info is not None:
            pub_count = max(1, int(run_info["published_articles_count"]))
            art_cost = (Decimal(str(run_info["cost_usd"])) / Decimal(pub_count)).quantize(
                Decimal("0.000001")
            )
        else:  # pragma: no cover
            art_cost = Decimal("0.000000")
        item = dict(art)
        item["cost_usd"] = art_cost
        item["under_pilot_target"] = art_cost < PILOT_ARTICLE_COST_TARGET_USD
        published_articles.append(item)

    published_articles.sort(
        key=lambda a: str(a.get("published_at") or a.get("created_at") or ""),
        reverse=True,
    )
    return published_articles


def _execute_cost_summary(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
    campaign_id: uuid.UUID | None,
    reference_date: datetime | None,
) -> dict[str, Any]:
    require_member(conn, workspace_id=workspace_id, user_id=user_id)
    campaign = _resolve_cost_summary_campaign(
        conn, workspace_id=workspace_id, campaign_id=campaign_id
    )

    monthly_cap = (
        Decimal(str(campaign["monthly_cap_usd"])).quantize(Decimal("0.01"))
        if campaign is not None
        else Decimal("0.00")
    )
    run_cap = (
        Decimal(str(campaign["run_cap_usd"])).quantize(Decimal("0.01"))
        if campaign is not None
        else Decimal("0.00")
    )
    monthly_spend = db.get_monthly_spend(
        conn, workspace_id=workspace_id, reference_date=reference_date
    ).quantize(Decimal("0.000001"))
    monthly_remaining = max(Decimal("0.000000"), monthly_cap - monthly_spend)

    runs = db.list_runs_with_usage_summary(conn, workspace_id=workspace_id, campaign_id=campaign_id)
    runs_by_id = {uuid.UUID(str(r["run_id"])): r for r in runs}
    total_spend = sum((r["cost_usd"] for r in runs), Decimal("0.000000")).quantize(
        Decimal("0.000001")
    )
    avg_run_cost = (
        (total_spend / Decimal(len(runs))).quantize(Decimal("0.000001"))
        if runs
        else Decimal("0.000000")
    )

    raw_articles = db.list_published_articles_with_costs(
        conn, workspace_id=workspace_id, campaign_id=campaign_id
    )
    published_articles = _build_published_articles_with_costs(raw_articles, runs_by_id)
    total_article_spend = sum((a["cost_usd"] for a in published_articles), Decimal("0.000000"))
    avg_article_cost = (
        (total_article_spend / Decimal(len(published_articles))).quantize(Decimal("0.000001"))
        if published_articles
        else Decimal("0.000000")
    )
    within_target = all(bool(a["under_pilot_target"]) for a in published_articles)

    return {
        "campaign_id": campaign["id"] if campaign is not None else None,
        "campaign_name": str(campaign["name"]) if campaign is not None else None,
        "monthly_spend_usd": monthly_spend,
        "monthly_cap_usd": monthly_cap,
        "monthly_remaining_usd": monthly_remaining,
        "run_cap_usd": run_cap,
        "total_spend_usd": total_spend,
        "runs": runs,
        "average_cost_per_run_usd": avg_run_cost,
        "published_articles": published_articles,
        "average_cost_per_published_article_usd": avg_article_cost,
        "pilot_target_usd": PILOT_ARTICLE_COST_TARGET_USD,
        "within_pilot_target": within_target,
    }


MCP_BUDGET_EXCEPTIONS: tuple[type[BaseException], ...] = (
    budget.BudgetCapReached,
    budget.MonthlyCapReached,
)
# Refused outbound URL (SSRF guard); the API maps it to a fixed message.
SafeHTTPError = safe_http.SafeHTTPError
MCP_STATE_EXCEPTIONS: tuple[type[BaseException], ...] = (IntegrationMissing,)


def _execute_preflight_mcp_spend(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    run_id: uuid.UUID | None,
    estimated_cost: Decimal,
) -> dict[str, Any]:
    campaign = _select_primary_campaign(db.list_campaigns(conn, workspace_id=workspace_id))
    monthly_spend = Decimal("0.000000")
    if campaign is not None:
        monthly_cap = Decimal(str(campaign["monthly_cap_usd"]))
        monthly_spend = budget.check_monthly_budget(
            conn, workspace_id=workspace_id, monthly_cap_usd=monthly_cap
        )
        if monthly_spend + estimated_cost > monthly_cap:
            raise budget.MonthlyCapReached(
                workspace_id, monthly_cap, monthly_spend + estimated_cost
            )

    if run_id is not None:
        run_row = db.get_run(conn, workspace_id=workspace_id, run_id=run_id)
        if run_row is not None:
            eff_cost = estimated_cost if estimated_cost > Decimal("0") else Decimal("0.000001")
            budget.check_run_budget(
                conn,
                workspace_id=workspace_id,
                run_id=run_id,
                run_cap_usd=Decimal(str(run_row["run_cap_usd"])),
                estimated_cost=eff_cost,
            )
    return {"workspace_id": workspace_id, "run_id": run_id, "monthly_spend_usd": monthly_spend}


def preflight_mcp_spend(
    conn: psycopg.Connection[Any] | None = None,
    *,
    workspace_id: uuid.UUID,
    run_id: uuid.UUID | None = None,
    estimated_cost: Decimal = Decimal("0.000000"),
) -> dict[str, Any]:
    """Enforce monthly and per-run spend caps before any MCP generative operation (ADR-016)."""
    if conn is not None:
        return _execute_preflight_mcp_spend(
            conn, workspace_id=workspace_id, run_id=run_id, estimated_cost=estimated_cost
        )
    with db.get_connection() as managed_conn:
        return _execute_preflight_mcp_spend(
            managed_conn, workspace_id=workspace_id, run_id=run_id, estimated_cost=estimated_cost
        )


def _resolve_mcp_llm(  # noqa: PLR0913
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    run_id: uuid.UUID,
    offline: bool | None,
    llm_adapter: LLMPort | None,
    run_row: dict[str, Any] | None = None,
) -> tuple[LLMPort, bool]:
    from engine import pipeline
    from engine.integrations.fakes import FakeLLM

    try:
        resolved_llm: LLMPort = pipeline._resolve_port_adapter(
            conn,
            workspace_id=workspace_id,
            run_id=run_id,
            port="llm",
            explicit=llm_adapter,
            offline=offline,
            fallback_factory=FakeLLM,
            required_in_live=True,
        )
    except IntegrationMissing as exc:
        if run_row is not None:
            pipeline._mark_integration_missing(conn, workspace_id, run_id, run_row, exc)
        msg = f"Missing required integration '{exc.port}' for workspace {workspace_id}"
        raise ValueError(msg) from exc
    except IntegrationMisconfigured as exc:
        if run_row is not None:
            pipeline._finish_run(
                conn,
                workspace_id,
                run_id,
                run_row["campaign_id"],
                status="failed",
                error={"message": str(exc)},
            )
        raise
    is_fake = offline is True or resolved_llm.__class__.__name__.startswith("Fake")
    return resolved_llm, bool(is_fake and offline is not False)


def _ensure_mcp_offline_allowed(offline: bool | None) -> None:
    if offline is True and _is_non_local_environment():
        msg = "Offline fake adapters are forbidden in staging or production"
        raise PermissionError(msg)


def _resolve_approval_run(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    run_id: uuid.UUID | None,
) -> dict[str, Any] | None:
    if run_id is not None:
        run_row = db.get_run(conn, workspace_id=workspace_id, run_id=run_id)
        if run_row is None:
            msg = f"Run {run_id} not found"
            raise ValueError(msg)
        return run_row

    scored = db.list_opportunities(conn, workspace_id=workspace_id, status="scored")
    if not scored:
        return None
    scored_run_ids = {uuid.UUID(str(opp["run_id"])) for opp in scored}
    runs = db.list_runs(conn, workspace_id=workspace_id)
    with_ideas = [r for r in runs if uuid.UUID(str(r["id"])) in scored_run_ids]
    return _newest_run(with_ideas)


def _resolve_approval_limit(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    run_row: dict[str, Any],
    camp_row: dict[str, Any] | None,
    requested_limit: int | None,
) -> int:
    if requested_limit is not None:
        return min(max(1, requested_limit), 30)
    run_meta = _resolve_report_run_meta(
        conn,
        workspace_id=workspace_id,
        run_id=uuid.UUID(str(run_row["id"])),
        camp_row=camp_row,
    )
    return min(max(5, int(run_meta["target_themes_count"])), 30)


def _execute_list_topics_for_approval(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
    run_id: uuid.UUID | None,
    limit: int | None,
) -> list[dict[str, Any]]:
    require_member(conn, workspace_id=workspace_id, user_id=user_id)
    run_row = _resolve_approval_run(conn, workspace_id=workspace_id, run_id=run_id)
    if run_row is None:
        return []

    target_run_id = uuid.UUID(str(run_row["id"]))
    camp_id = run_row.get("campaign_id")
    camp_row = (
        db.get_campaign(conn, workspace_id=workspace_id, campaign_id=camp_id) if camp_id else None
    )
    articles_per_week = int(camp_row.get("articles_per_week", 1)) if camp_row else 1
    eff_limit = _resolve_approval_limit(
        conn, workspace_id=workspace_id, run_row=run_row, camp_row=camp_row, requested_limit=limit
    )
    raw_items = db.get_opportunity_report_items(
        conn, workspace_id=workspace_id, run_id=target_run_id, limit=max(eff_limit, 100)
    )
    scored_raw = [it for it in raw_items if it.get("status") == "scored"][:eff_limit]
    items, _ = _build_report_items_for_run(
        conn,
        workspace_id=workspace_id,
        run_id=target_run_id,
        raw_items=scored_raw,
        articles_per_week=articles_per_week,
    )
    for item in items:
        item["run_id"] = target_run_id
    return items


@_authorized
def list_topics_for_approval(
    conn: psycopg.Connection[Any] | None = None,
    *,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
    run_id: uuid.UUID | None = None,
    limit: int | None = None,
) -> list[dict[str, Any]]:
    """List Gate 1 opportunities strictly in status 'scored' for a workspace (M5-04)."""
    if conn is not None:
        return _execute_list_topics_for_approval(
            conn, workspace_id=workspace_id, user_id=user_id, run_id=run_id, limit=limit
        )
    with db.get_connection() as managed_conn:
        return _execute_list_topics_for_approval(
            managed_conn,
            workspace_id=workspace_id,
            user_id=user_id,
            run_id=run_id,
            limit=limit,
        )


def _resolve_mcp_research_run(  # noqa: PLR0913
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    campaign_id: uuid.UUID,
    user_id: uuid.UUID,
    run_id: uuid.UUID | None,
    window_days: int,
) -> dict[str, Any]:
    from engine import pipeline, scheduler

    if run_id is not None:
        run_row = db.get_run(conn, workspace_id=workspace_id, run_id=run_id)
        if run_row is None:
            msg = f"Run {run_id} not found"
            raise ValueError(msg)
    else:
        existing_runs = db.list_runs(conn, workspace_id=workspace_id, campaign_id=campaign_id)
        active = next(
            (r for r in existing_runs if r.get("status") in ("queued", "running", "blocked")),
            None,
        )
        if active is not None:
            run_row = active
        else:
            new_run_id = scheduler.trigger_campaign_run(
                conn,
                workspace_id=workspace_id,
                campaign_id=campaign_id,
                trigger="manual",
                window_days=window_days,
                created_by=user_id,
            )
            loaded = db.get_run(conn, workspace_id=workspace_id, run_id=new_run_id)
            if loaded is None:  # pragma: no cover - FK guaranteed
                msg = f"Run {new_run_id} not found"
                raise ValueError(msg)
            run_row = loaded

    target_run_id = uuid.UUID(str(run_row["id"]))
    transitioned = pipeline._transition_initial_run_status(
        conn, workspace_id, target_run_id, run_row
    )
    if transitioned.get("status") != "running":
        msg = f"Run {target_run_id} is in status '{transitioned.get('status')}', expected active"
        raise ValueError(msg)
    return transitioned


def _format_mcp_research_documents(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    run_id: uuid.UUID,
) -> list[dict[str, Any]]:
    records = db.list_research_records(conn, workspace_id=workspace_id, run_id=run_id)
    docs_out: list[dict[str, Any]] = []
    for rec in records:
        doc_id = uuid.UUID(str(rec["document_id"]))
        doc = db.get_document(conn, workspace_id=workspace_id, document_id=doc_id)
        if doc is None:  # pragma: no cover - FK guaranteed
            continue
        payload = rec.get("payload") or {}
        text = str(doc.get("extracted_text") or payload.get("summary") or "")
        docs_out.append(
            {
                "document_id": doc_id,
                "record_id": uuid.UUID(str(rec["id"])),
                "record_status": str(rec.get("status") or "extracted"),
                "url": str(doc["url"]),
                "canonical_url": str(doc["canonical_url"]),
                "title": str(doc["title"]),
                "published_at": doc.get("published_at"),
                "date_status": str(doc["date_status"]),
                "fetch_status": str(doc["fetch_status"]),
                "extracted_passage": text[:1200],
                "summary": str(payload.get("summary") or ""),
                "facts": list(payload.get("facts") or []),
            }
        )
    return docs_out


def _execute_run_mcp_research(
    conn: psycopg.Connection[Any],
    params: dict[str, Any],
) -> dict[str, Any]:
    from engine import pipeline, research

    workspace_id: uuid.UUID = params["workspace_id"]
    user_id: uuid.UUID = params["user_id"]
    offline: bool | None = params.get("offline")
    _ensure_mcp_offline_allowed(offline)
    require_member(conn, workspace_id=workspace_id, user_id=user_id)

    campaign = _select_primary_campaign(db.list_campaigns(conn, workspace_id=workspace_id))
    if campaign is None:
        msg = f"Workspace {workspace_id} has no configured campaign"
        raise ValueError(msg)

    camp_id = uuid.UUID(str(campaign["id"]))
    override_snapshot = _validate_run_overrides(
        candidate_themes_count=params.get("max_themes"),
        research_depth=params.get("research_depth"),
    )
    run_row = _resolve_mcp_research_run(
        conn,
        workspace_id=workspace_id,
        campaign_id=camp_id,
        user_id=user_id,
        run_id=params.get("run_id"),
        window_days=int(params.get("window_days", 7)),
    )
    target_run_id = uuid.UUID(str(run_row["id"]))
    if override_snapshot:
        events.emit(
            conn,
            workspace_id=workspace_id,
            event_type="run.config_snapshot",
            entity_type="run",
            entity_id=target_run_id,
            payload=override_snapshot,
            actor_user_id=user_id,
        )
    budget.check_run_budget(
        conn,
        workspace_id=workspace_id,
        run_id=target_run_id,
        run_cap_usd=Decimal(str(run_row["run_cap_usd"])),
        estimated_cost=Decimal("0.000000"),
    )
    try:
        f_adapter, ns_adapter, ext_adapter, l_adapter = pipeline._resolve_run_adapters(
            conn,
            ws_id=workspace_id,
            run_id=target_run_id,
            offline=offline,
            feed_adapter=params.get("feed_adapter"),
            news_search_adapter=params.get("news_search_adapter"),
            extractor_adapter=params.get("extractor_adapter"),
            llm_adapter=params.get("llm_adapter"),
        )
    except IntegrationMissing as exc:
        pipeline._mark_integration_missing(conn, workspace_id, target_run_id, run_row, exc)
        msg = f"Missing required integration '{exc.port}' for workspace {workspace_id}"
        raise ValueError(msg) from exc
    except IntegrationMisconfigured as exc:
        pipeline._finish_run(
            conn,
            workspace_id,
            target_run_id,
            run_row["campaign_id"],
            status="failed",
            error={"message": str(exc)},
        )
        raise

    research.collect(
        conn,
        run_row,
        feed_adapter=f_adapter,
        news_search_adapter=ns_adapter,
        extractor_adapter=ext_adapter,
        llm_adapter=l_adapter,
    )
    clean_query = str(params.get("query") or "").strip()
    if clean_query:
        window_start = run_row.get("window_start")
        since_date = window_start.date() if isinstance(window_start, datetime) else None
        found = ns_adapter.search(
            clean_query,
            locale=str(campaign.get("locale") or "pt-BR"),
            market=str(campaign.get("market") or "BR"),
            since=since_date,
        )
        research._process_collected_items(
            conn,
            workspace_id=workspace_id,
            run_id=target_run_id,
            source_row={"id": None, "name": "topic-search", "role": "news"},
            items=found,
            seen_canonicals=set(),
            extractor_adapter=ext_adapter,
            llm_adapter=l_adapter,
        )
        research.dedup(conn, run_row)

    documents = _format_mcp_research_documents(
        conn, workspace_id=workspace_id, run_id=target_run_id
    )
    run_meta = _resolve_report_run_meta(
        conn, workspace_id=workspace_id, run_id=target_run_id, camp_row=campaign
    )
    return {
        "workspace_id": workspace_id,
        "run_id": target_run_id,
        "query": clean_query or None,
        "target_themes_count": run_meta["target_themes_count"],
        "research_depth": run_meta["research_depth"],
        "document_count": len(documents),
        "documents": documents,
    }


@_authorized
def run_mcp_research(  # noqa: PLR0913
    conn: psycopg.Connection[Any] | None = None,
    *,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
    query: str | None = None,
    run_id: uuid.UUID | None = None,
    window_days: int = 7,
    offline: bool | None = None,
    max_themes: int | None = None,
    research_depth: str | None = None,
    feed_adapter: FeedSourcePort | None = None,
    news_search_adapter: NewsSearchPort | None = None,
    extractor_adapter: ExtractorPort | None = None,
    llm_adapter: LLMPort | None = None,
) -> dict[str, Any]:
    """Run membership-checked research collection for MCP without silent prod fakes (M5-04)."""
    params: dict[str, Any] = {
        "workspace_id": workspace_id,
        "user_id": user_id,
        "query": query,
        "run_id": run_id,
        "window_days": window_days,
        "offline": offline,
        "max_themes": max_themes,
        "research_depth": research_depth,
        "feed_adapter": feed_adapter,
        "news_search_adapter": news_search_adapter,
        "extractor_adapter": extractor_adapter,
        "llm_adapter": llm_adapter,
    }
    if conn is not None:
        return _execute_run_mcp_research(conn, params)
    with db.get_connection() as managed_conn:
        return _execute_run_mcp_research(managed_conn, params)


def _execute_score_mcp_topics(  # noqa: PLR0913
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
    run_id: uuid.UUID | None,
    offline: bool | None,
    llm_adapter: LLMPort | None,
) -> dict[str, Any]:
    from engine import pipeline
    from engine.strategy import score

    _ensure_mcp_offline_allowed(offline)
    require_member(conn, workspace_id=workspace_id, user_id=user_id)

    if run_id is not None:
        run_row = db.get_run(conn, workspace_id=workspace_id, run_id=run_id)
        if run_row is None:
            msg = f"Run {run_id} not found"
            raise ValueError(msg)
    else:
        run_row = run_to_score(db.list_runs(conn, workspace_id=workspace_id))
        if run_row is None:
            msg = f"No runs found for workspace {workspace_id}; run research first"
            raise ValueError(msg)

    target_run_id = uuid.UUID(str(run_row["id"]))
    _execute_preflight_mcp_spend(
        conn,
        workspace_id=workspace_id,
        run_id=target_run_id,
        estimated_cost=Decimal("0.000000"),
    )
    resolved_llm, _ = _resolve_mcp_llm(
        conn,
        workspace_id=workspace_id,
        run_id=target_run_id,
        offline=offline,
        llm_adapter=llm_adapter,
        run_row=run_row,
    )

    run_row = pipeline._transition_initial_run_status(conn, workspace_id, target_run_id, run_row)
    if run_row.get("status") == "running":
        db.update_run_status(
            conn,
            workspace_id=workspace_id,
            run_id=target_run_id,
            expected_status="running",
            new_status="running",
            stage="score",
        )
    score.score_run(conn, run_row, llm_adapter=resolved_llm)
    if run_row.get("status") == "running":
        db.update_run_status(
            conn,
            workspace_id=workspace_id,
            run_id=target_run_id,
            expected_status="running",
            new_status="running",
            stage="report",
        )
        pipeline._finish_run(
            conn, workspace_id, target_run_id, run_row["campaign_id"], status="completed"
        )
    return _execute_report(conn, workspace_id=workspace_id, run_id=target_run_id)


@_authorized
def score_mcp_topics(  # noqa: PLR0913
    conn: psycopg.Connection[Any] | None = None,
    *,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
    run_id: uuid.UUID | None = None,
    offline: bool | None = None,
    llm_adapter: LLMPort | None = None,
) -> dict[str, Any]:
    """Score verified research records for a workspace run and return ranked report (M5-04)."""
    if conn is not None:
        return _execute_score_mcp_topics(
            conn,
            workspace_id=workspace_id,
            user_id=user_id,
            run_id=run_id,
            offline=offline,
            llm_adapter=llm_adapter,
        )
    with db.get_connection() as managed_conn:
        return _execute_score_mcp_topics(
            managed_conn,
            workspace_id=workspace_id,
            user_id=user_id,
            run_id=run_id,
            offline=offline,
            llm_adapter=llm_adapter,
        )


def _collect_doc_passages(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    doc_ids: list[uuid.UUID],
) -> list[str]:
    passages: list[str] = []
    docs = [
        doc
        for doc_id in dict.fromkeys(doc_ids)
        if (doc := db.get_document(conn, workspace_id=workspace_id, document_id=doc_id)) is not None
    ]
    for doc in docs:
        raw_meta = doc.get("meta")
        meta: dict[str, Any] = raw_meta if isinstance(raw_meta, dict) else {}
        parts = [
            str(doc.get("extracted_text") or "").strip(),
            str(meta.get("summary") or "").strip(),
            *[str(f).strip() for f in (meta.get("facts") or [])],
        ]
        joined = "\n".join(p for p in parts if p)
        if joined:
            passages.append(joined)
    return passages


def _load_draft_claim_texts(
    draft_row: dict[str, Any],
    claim_rows: list[dict[str, Any]],
) -> list[str]:
    raw_claims = [row.get("text") for row in claim_rows]
    if not raw_claims:
        payload_claims = (draft_row.get("payload") or {}).get("claims") or []
        raw_claims = [c.get("text") for c in payload_claims if isinstance(c, dict)]
    return [str(t).strip() for t in raw_claims if str(t or "").strip()]


def _load_draft_passages(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    claim_rows: list[dict[str, Any]],
    ctx: dict[str, Any],
) -> list[str]:
    doc_ids = [
        uuid.UUID(str(row["document_id"]))
        for row in claim_rows
        if row.get("document_id") is not None
    ]
    if ctx.get("primary_document_id") is not None:
        doc_ids.append(uuid.UUID(str(ctx["primary_document_id"])))
    return _collect_doc_passages(conn, workspace_id=workspace_id, doc_ids=doc_ids)


def _resolve_verify_claims_inputs(
    conn: psycopg.Connection[Any],
    params: dict[str, Any],
) -> tuple[uuid.UUID | None, list[str], list[str]]:
    workspace_id: uuid.UUID = params["workspace_id"]
    draft_id: uuid.UUID | None = params.get("draft_id")
    run_id: uuid.UUID | None = params.get("run_id")
    claim_texts = [str(c).strip() for c in (params.get("claims") or ()) if str(c).strip()]
    passages = [str(p).strip() for p in (params.get("passages") or ()) if str(p).strip()]
    # The ledger row needs a run of this workspace (ADR-016): refuse before any paid request.
    if run_id is not None and db.get_run(conn, workspace_id=workspace_id, run_id=run_id) is None:
        msg = f"Run {run_id} not found"
        raise ValueError(msg)

    if draft_id is None:
        if not claim_texts:
            msg = "claims or draft_id with persisted claims is required"
            raise ValueError(msg)
        return run_id, claim_texts, passages

    draft_row = db.get_draft(conn, workspace_id=workspace_id, draft_id=draft_id)
    ctx = db.get_draft_evaluation_context(conn, workspace_id=workspace_id, draft_id=draft_id)
    if draft_row is None or ctx is None:
        msg = f"Draft {draft_id} not found"
        raise ValueError(msg)

    target_run_id = run_id or uuid.UUID(str(ctx["run_id"]))
    claim_rows = db.list_draft_claims(conn, workspace_id=workspace_id, draft_id=draft_id)
    if not claim_texts:
        claim_texts = _load_draft_claim_texts(draft_row, claim_rows)
    if not claim_texts:
        msg = f"Draft {draft_id} has no factual claims to verify"
        raise ValueError(msg)
    if not passages:
        passages = _load_draft_passages(
            conn, workspace_id=workspace_id, claim_rows=claim_rows, ctx=ctx
        )
    return target_run_id, claim_texts, passages


def _record_verify_claims_usage(  # noqa: PLR0913
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    run_id: uuid.UUID | None,
    draft_id: uuid.UUID | None,
    model: str,
    units: int,
    cost: Decimal,
) -> None:
    """The row for the Jev call, or for the claims the deterministic check judged.

    LLM escalations have their own rows (structured_call), so they are not counted here.
    """
    db.record_usage(
        conn,
        workspace_id=workspace_id,
        run_id=run_id,
        stage="verify_claims",
        kind="llm",
        vendor="deterministic" if model == "deterministic:v1" else "openrouter",
        model=model,
        units=Decimal(units),
        cost_usd=cost.quantize(Decimal("0.000001")),
        entity_type="draft" if draft_id is not None else None,
        entity_id=draft_id,
    )


class _LedgeredClaimLLM:
    """Send claim escalations through `llm.structured_call`, so each is priced (ADR-016).

    OpenRouter rows carry `usage.cost`; `openai_compat`/`ollama` rows carry
    `unit_cost_usd` per request, and an unpriced public endpoint is refused first.
    """

    def __init__(
        self,
        conn: psycopg.Connection[Any],
        workspace_id: uuid.UUID,
        run_id: uuid.UUID | None,
        llm: LLMPort,
        draft_id: uuid.UUID | None = None,
    ) -> None:
        self._conn, self._workspace_id, self._run_id, self._llm = conn, workspace_id, run_id, llm
        self._entity = ("draft", draft_id) if draft_id is not None else None

    def healthcheck(self) -> None:  # pragma: no cover - verify_claims never health-checks
        self._llm.healthcheck()

    def complete(self, prompt: str, schema: type[Any] | None = None) -> dict[str, Any]:
        from engine import llm as llm_mod

        result = llm_mod.structured_call(
            stage="verify_claims",
            model_cls=cast(type[BaseModel], schema),  # claims always pass a schema
            prompt="Answer the request in the user message with JSON only.",
            input=prompt,  # claim and source go in the user turn, not the cached system turn
            workspace_id=self._workspace_id,
            run_id=self._run_id,
            conn=self._conn,
            plugin=self._llm,
            max_retries=0,
            entity=self._entity,
        )
        dumped: dict[str, Any] = result.model_dump()
        return dumped


def _execute_verify_claims(
    conn: psycopg.Connection[Any],
    params: dict[str, Any],
) -> dict[str, Any]:
    from engine.quality import claims as claims_mod

    workspace_id: uuid.UUID = params["workspace_id"]
    user_id: uuid.UUID = params["user_id"]
    draft_id: uuid.UUID | None = params.get("draft_id")
    offline: bool | None = params.get("offline")
    jev_api_key: str | None = params.get("jev_api_key")
    resolved_llm: LLMPort | None = params.get("llm_adapter")

    _ensure_mcp_offline_allowed(offline)
    require_member(conn, workspace_id=workspace_id, user_id=user_id)
    target_run_id, claim_texts, passages = _resolve_verify_claims_inputs(conn, params)
    _execute_preflight_mcp_spend(
        conn, workspace_id=workspace_id, run_id=target_run_id, estimated_cost=Decimal("0.000000")
    )

    if resolved_llm is None and not jev_api_key:
        resolved_llm, _ = _resolve_mcp_llm(
            conn,
            workspace_id=workspace_id,
            run_id=target_run_id or uuid.UUID(int=0),
            offline=offline,
            llm_adapter=None,
        )

    escalation_llm = (
        _LedgeredClaimLLM(conn, workspace_id, target_run_id, resolved_llm, draft_id)
        if resolved_llm is not None and not claims_mod.is_unconfigured_fake_llm(resolved_llm)
        else resolved_llm
    )
    # ponytail: month-spend delta; a concurrent row in the same window inflates only this
    # reported total, never the ledger. Return the cost from structured_call if that matters.
    spend_before = db.get_monthly_spend(conn, workspace_id=workspace_id)
    record = functools.partial(
        _record_verify_claims_usage,
        conn,
        workspace_id=workspace_id,
        run_id=target_run_id,
        draft_id=draft_id,
    )
    jev_used: list[bool] = []

    def record_jev(cost: Decimal, units: int) -> None:  # before any escalation (ADR-016)
        jev_used.append(True)
        record(model=claims_mod.JEV_MODEL, units=units, cost=cost)

    results = claims_mod.verify_claims_against_sources(
        claim_texts,
        passages,
        llm=escalation_llm,
        jev_api_key=jev_api_key,
        on_jev_cost=record_jev,
    )
    deterministic = sum(1 for r in results if r.judge != "llm")
    if deterministic and not jev_used:
        record(model="deterministic:v1", units=deterministic, cost=Decimal(0))
    total_cost = db.get_monthly_spend(conn, workspace_id=workspace_id) - spend_before

    serialized = [
        {
            "claim": r.claim,
            "verdict": r.verdict,
            "confidence": r.confidence,
            "evidence_quote": r.evidence_quote,
            "cost_usd": r.cost_usd,
            "judge": r.judge,
        }
        for r in results
    ]
    return {
        "workspace_id": workspace_id,
        "draft_id": draft_id,
        "run_id": target_run_id,
        "verified_count": len(serialized),
        "supported_count": sum(1 for r in results if r.verdict == "supported"),
        "refuted_count": sum(1 for r in results if r.verdict == "refuted"),
        "unverifiable_count": sum(1 for r in results if r.verdict == "unverifiable"),
        "total_cost_usd": total_cost,
        "results": serialized,
    }


@_authorized
def verify_claims(  # noqa: PLR0913
    conn: psycopg.Connection[Any] | None = None,
    *,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
    draft_id: uuid.UUID | None = None,
    claims: Sequence[str] | None = None,
    passages: Sequence[str] | None = None,
    run_id: uuid.UUID | None = None,
    offline: bool | None = None,
    llm_adapter: LLMPort | None = None,
    jev_api_key: str | None = None,
) -> dict[str, Any]:
    """Verify factual claims at runtime without evals/ and record usage (ADR-026, M5-05)."""
    params: dict[str, Any] = {
        "workspace_id": workspace_id,
        "user_id": user_id,
        "draft_id": draft_id,
        "claims": claims,
        "passages": passages,
        "run_id": run_id,
        "offline": offline,
        "llm_adapter": llm_adapter,
        "jev_api_key": jev_api_key,
    }
    if conn is not None:
        return _execute_verify_claims(conn, params)
    with db.get_connection() as managed_conn:
        return _execute_verify_claims(managed_conn, params)


def _execute_preview_verify_claims(
    conn: psycopg.Connection[Any], *, workspace_id: uuid.UUID, draft_id: uuid.UUID
) -> dict[str, Any]:
    draft_row = db.get_draft(conn, workspace_id=workspace_id, draft_id=draft_id)
    if draft_row is None:
        msg = f"Draft {draft_id} not found"
        raise ValueError(msg)
    claim_rows = db.list_draft_claims(conn, workspace_id=workspace_id, draft_id=draft_id)
    # ponytail: average paid re-verification per draft, not per claim; the ledger has no
    # claim count for LLM escalations. Scale by claims if drafts vary a lot in size.
    average = db.get_average_entity_stage_cost(
        conn, workspace_id=workspace_id, stage="verify_claims", entity_type="draft"
    )
    return {
        "claims_count": len(_load_draft_claim_texts(draft_row, claim_rows)),
        "estimate_usd": None if average is None else str(average.quantize(Decimal("0.000001"))),
        "cost_tracked": _llm_reports_real_cost(conn, workspace_id),
    }


@_authorized
def preview_verify_claims(
    conn: psycopg.Connection[Any] | None = None,
    *,
    workspace_id: uuid.UUID,
    draft_id: uuid.UUID,
    user_id: uuid.UUID,
) -> dict[str, Any]:
    """Claim count and rough cost of Re-verify claims from usage_ledger; no LLM call (M18-06)."""
    del user_id
    if conn is not None:
        return _execute_preview_verify_claims(conn, workspace_id=workspace_id, draft_id=draft_id)
    with db.get_connection() as managed_conn:
        return _execute_preview_verify_claims(
            managed_conn, workspace_id=workspace_id, draft_id=draft_id
        )


def get_draft_workspace_id(
    conn: psycopg.Connection[Any] | None = None,
    *,
    draft_id: uuid.UUID,
) -> uuid.UUID | None:
    """Resolve owning workspace UUID for a draft ID without trusting caller hints."""
    if conn is not None:
        return db.get_draft_workspace_id(conn, draft_id=draft_id)
    with db.get_connection() as managed_conn:
        return db.get_draft_workspace_id(managed_conn, draft_id=draft_id)


def _resolve_brief_cited_documents(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    brief_row: dict[str, Any],
) -> list[dict[str, Any]]:
    payload = brief_row.get("payload") or {}
    doc_ids = [
        uuid.UUID(str(rf["source_id"]))
        for rf in (payload.get("required_facts") or [])
        if isinstance(rf, dict) and rf.get("source_id")
    ]
    cited: list[dict[str, Any]] = []
    for doc_id in dict.fromkeys(doc_ids):
        doc = db.get_document(conn, workspace_id=workspace_id, document_id=doc_id)
        if doc is not None:
            cited.append(
                {
                    "id": doc["id"],
                    "title": doc["title"],
                    "url": doc["url"],
                    "canonical_url": doc["canonical_url"],
                    "published_at": doc.get("published_at"),
                    "date_status": doc.get("date_status"),
                }
            )
    return cited


def _brief_needs_regeneration(
    existing: dict[str, Any] | None,
    opp_ctx: dict[str, Any],
    params: dict[str, Any],
) -> bool:
    if existing is None or params.get("force_regenerate"):
        return True
    # Exact: a stored "Blog" from the old fallback cannot be written, so it is made again.
    req_format = str(params.get("format_slug") or "blog")
    existing_payload = existing.get("payload") or {}
    existing_format = str(existing_payload.get("format") or "blog")
    if existing_format != req_format:
        return True
    req_funnel = params.get("funnel_stage")
    if req_funnel:
        cur_funnel = (
            str(
                existing_payload.get("funnel_stage")
                or existing.get("funnel_stage")
                or opp_ctx.get("funnel_stage")
                or "mofu"
            )
            .strip()
            .lower()
        )
        if cur_funnel != str(req_funnel).strip().lower():
            return True
    return False


def _execute_get_or_create_mcp_brief(
    conn: psycopg.Connection[Any],
    params: dict[str, Any],
) -> dict[str, Any]:
    workspace_id: uuid.UUID = params["workspace_id"]
    opportunity_id: uuid.UUID = params["opportunity_id"]
    user_id: uuid.UUID = params["user_id"]
    offline: bool | None = params.get("offline")

    _ensure_mcp_offline_allowed(offline)
    require_member(conn, workspace_id=workspace_id, user_id=user_id)
    opp_ctx = db.get_opportunity_context(
        conn, workspace_id=workspace_id, opportunity_id=opportunity_id
    )
    if opp_ctx is None:
        msg = f"Opportunity {opportunity_id} not found"
        raise ValueError(msg)

    run_id = uuid.UUID(str(opp_ctx["run_id"]))
    existing = db.get_latest_brief_for_opportunity(
        conn, workspace_id=workspace_id, opportunity_id=opportunity_id
    )
    created = False
    # Also for a reused brief: a stored format that no pack has could not be written.
    config.require_format_pack(str(params.get("format_slug") or "blog"))
    if existing is None or _brief_needs_regeneration(existing, opp_ctx, params):
        _execute_preflight_mcp_spend(
            conn, workspace_id=workspace_id, run_id=run_id, estimated_cost=Decimal("0.000000")
        )
        resolved_llm, eff_offline = _resolve_mcp_llm(
            conn,
            workspace_id=workspace_id,
            run_id=run_id,
            offline=offline,
            llm_adapter=params.get("llm_adapter"),
        )
        brief_row = _execute_generate_brief(
            conn,
            {
                "workspace_id": workspace_id,
                "opportunity_id": opportunity_id,
                "user_id": user_id,
                "offline": eff_offline,
                "llm_adapter": resolved_llm,
                "keyword_provider": params.get("keyword_provider"),
                "news_search_adapter": params.get("news_search_adapter"),
                "extractor_adapter": params.get("extractor_adapter"),
                "format_slug": str(params.get("format_slug") or "blog"),
                "funnel_stage": params.get("funnel_stage"),
                "research_depth": params.get("research_depth"),
            },
        )
        created = True
    else:
        brief_row = existing

    payload = brief_row.get("payload") or {}
    eff_funnel = str(
        params.get("funnel_stage")
        or payload.get("funnel_stage")
        or brief_row.get("funnel_stage")
        or opp_ctx.get("funnel_stage")
        or "mofu"
    )
    eff_depth = str(
        brief_row.get("research_depth")
        or params.get("research_depth")
        or (opp_ctx.get("campaign_config") or {}).get("research_depth")
        or "standard"
    )
    return {
        **brief_row,
        "run_id": run_id,
        "created": created,
        "funnel_stage": eff_funnel,
        "research_depth": eff_depth,
        "hydration_fallback": bool(brief_row.get("hydration_fallback", False)),
        "primary_keyword": payload.get("primary_keyword"),
        "outline": payload.get("outline"),
        "cited_documents": _resolve_brief_cited_documents(
            conn, workspace_id=workspace_id, brief_row=brief_row
        ),
    }


@_authorized
def get_or_create_mcp_brief(  # noqa: PLR0913
    conn: psycopg.Connection[Any] | None = None,
    *,
    workspace_id: uuid.UUID,
    opportunity_id: uuid.UUID,
    user_id: uuid.UUID,
    force_regenerate: bool = False,
    offline: bool | None = None,
    llm_adapter: LLMPort | None = None,
    format_slug: str = "blog",
    funnel_stage: str | None = None,
    research_depth: str | None = None,
) -> dict[str, Any]:
    """Return latest brief or generate a budget-preflighted editorial brief via MCP (M5-05)."""
    params: dict[str, Any] = {
        "workspace_id": workspace_id,
        "opportunity_id": opportunity_id,
        "user_id": user_id,
        "force_regenerate": force_regenerate,
        "offline": offline,
        "llm_adapter": llm_adapter,
        "format_slug": format_slug,
        "funnel_stage": funnel_stage,
        "research_depth": research_depth,
    }
    if conn is not None:
        return _execute_get_or_create_mcp_brief(conn, params)
    with db.get_connection() as managed_conn:
        return _execute_get_or_create_mcp_brief(managed_conn, params)


def _execute_generate_mcp_draft(
    conn: psycopg.Connection[Any],
    params: dict[str, Any],
) -> dict[str, Any]:
    workspace_id: uuid.UUID = params["workspace_id"]
    brief_id: uuid.UUID = params["brief_id"]
    user_id: uuid.UUID = params["user_id"]
    offline: bool | None = params.get("offline")

    _ensure_mcp_offline_allowed(offline)
    require_member(conn, workspace_id=workspace_id, user_id=user_id)
    brief_ctx = db.get_brief_writing_context(conn, workspace_id=workspace_id, brief_id=brief_id)
    if brief_ctx is None:
        msg = f"Brief {brief_id} not found"
        raise ValueError(msg)

    run_id = uuid.UUID(str(brief_ctx["run_id"]))
    _execute_preflight_mcp_spend(
        conn, workspace_id=workspace_id, run_id=run_id, estimated_cost=Decimal("0.000000")
    )
    resolved_llm, eff_offline = _resolve_mcp_llm(
        conn,
        workspace_id=workspace_id,
        run_id=run_id,
        offline=offline,
        llm_adapter=params.get("llm_adapter"),
    )
    draft_row = _execute_write_draft(
        conn,
        {
            "workspace_id": workspace_id,
            "brief_id": brief_id,
            "user_id": user_id,
            "findings": params.get("findings"),
            "offline": eff_offline,
            "llm_adapter": resolved_llm,
            "model": params.get("model"),
        },
    )
    claims = db.list_draft_claims(
        conn, workspace_id=workspace_id, draft_id=uuid.UUID(str(draft_row["id"]))
    )
    return {**draft_row, "run_id": run_id, "claims": claims}


@_authorized
def generate_mcp_draft(  # noqa: PLR0913
    conn: psycopg.Connection[Any] | None = None,
    *,
    workspace_id: uuid.UUID,
    brief_id: uuid.UUID,
    user_id: uuid.UUID,
    findings: list[Any] | None = None,
    offline: bool | None = None,
    llm_adapter: LLMPort | None = None,
) -> dict[str, Any]:
    """Generate a spend-guarded FK-grounded draft and return persisted claims (M5-05)."""
    params: dict[str, Any] = {
        "workspace_id": workspace_id,
        "brief_id": brief_id,
        "user_id": user_id,
        "findings": findings,
        "offline": offline,
        "llm_adapter": llm_adapter,
    }
    if conn is not None:
        return _execute_generate_mcp_draft(conn, params)
    with db.get_connection() as managed_conn:
        return _execute_generate_mcp_draft(managed_conn, params)


def _execute_evaluate_mcp_draft(
    conn: psycopg.Connection[Any],
    params: dict[str, Any],
) -> dict[str, Any]:
    workspace_id: uuid.UUID = params["workspace_id"]
    draft_id: uuid.UUID = params["draft_id"]
    user_id: uuid.UUID = params["user_id"]
    offline: bool | None = params.get("offline")

    _ensure_mcp_offline_allowed(offline)
    require_member(conn, workspace_id=workspace_id, user_id=user_id)
    ctx = db.get_draft_evaluation_context(conn, workspace_id=workspace_id, draft_id=draft_id)
    if ctx is None:
        msg = f"Draft {draft_id} not found"
        raise ValueError(msg)

    run_id = uuid.UUID(str(ctx["run_id"]))
    _execute_preflight_mcp_spend(
        conn, workspace_id=workspace_id, run_id=run_id, estimated_cost=Decimal("0.000000")
    )
    resolved_llm: LLMPort | None = params.get("llm_adapter")
    eff_offline = bool(offline)
    det_only = bool(params.get("deterministic_only", False))
    if not det_only and params.get("llm_evaluator") is None:
        resolved_llm, eff_offline = _resolve_mcp_llm(
            conn,
            workspace_id=workspace_id,
            run_id=run_id,
            offline=offline,
            llm_adapter=resolved_llm,
        )

    outcome = _execute_evaluate_draft(
        conn,
        {
            "workspace_id": workspace_id,
            "draft_id": draft_id,
            "user_id": user_id,
            "offline": eff_offline,
            "llm_adapter": resolved_llm,
            "llm_evaluator": params.get("llm_evaluator"),
            "model": params.get("model"),
            "options": params.get("options"),
            "deterministic_only": det_only,
        },
    )
    report_obj = outcome["report"]
    draft_out = outcome.get("draft") or {}
    return {
        "draft_id": draft_id,
        "run_id": run_id,
        "status": draft_out.get("status"),
        "revision": int(draft_out.get("revision") or ctx["revision"]),
        "verdict": report_obj.verdict,
        "score": report_obj.score,
        "findings": [f.model_dump(mode="json") for f in report_obj.findings],
        "route": outcome["route"],
        "surfaced_to_owner": outcome["surfaced_to_owner"],
        "topic_returned_to_pool": outcome["topic_returned_to_pool"],
        "quality_report": outcome["quality_report"],
    }


@_authorized
def evaluate_mcp_draft(  # noqa: PLR0913
    conn: psycopg.Connection[Any] | None = None,
    *,
    workspace_id: uuid.UUID,
    draft_id: uuid.UUID,
    user_id: uuid.UUID,
    offline: bool | None = None,
    llm_adapter: LLMPort | None = None,
    llm_evaluator: Any = None,
    deterministic_only: bool = False,
) -> dict[str, Any]:
    """Run spend-preflighted deterministic and rubric draft evaluation via MCP (M5-05)."""
    params: dict[str, Any] = {
        "workspace_id": workspace_id,
        "draft_id": draft_id,
        "user_id": user_id,
        "offline": offline,
        "llm_adapter": llm_adapter,
        "llm_evaluator": llm_evaluator,
        "deterministic_only": deterministic_only,
    }
    if conn is not None:
        return _execute_evaluate_mcp_draft(conn, params)
    with db.get_connection() as managed_conn:
        return _execute_evaluate_mcp_draft(managed_conn, params)


def get_weekly_report_resource(
    conn: psycopg.Connection[Any] | None = None,
    *,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
) -> dict[str, Any]:
    """Return latest weekly report with Gate 1 topics and Gate 2 awaiting queue (M5-05)."""

    def _exec(c: psycopg.Connection[Any]) -> dict[str, Any]:
        require_member(c, workspace_id=workspace_id, user_id=user_id)
        run = _newest_run(db.list_runs(c, workspace_id=workspace_id))
        report_data = (
            _execute_report(c, workspace_id=workspace_id, run_id=uuid.UUID(str(run["id"])))
            if run
            else {"workspace_id": workspace_id, "run_id": None, "total_count": 0, "items": []}
        )
        awaiting_topics = _execute_list_topics_for_approval(
            c, workspace_id=workspace_id, user_id=user_id, run_id=None, limit=50
        )
        awaiting_drafts = _execute_list_draft_reviews(
            c, workspace_id=workspace_id, user_id=user_id, include_decided=False
        )
        return {
            **report_data,
            "awaiting_topics": awaiting_topics,
            "awaiting_drafts_count": len(awaiting_drafts),
        }

    if conn is not None:
        return _exec(conn)
    with db.get_connection() as managed_conn:
        return _exec(managed_conn)


def _create_completed_adhoc_run(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
) -> uuid.UUID:
    """Create a completed ad-hoc run without colliding with runs_one_active."""
    from engine import scheduler

    camp = budget.primary_campaign(db.list_campaigns(conn, workspace_id=workspace_id))
    if camp is None:
        msg = f"Workspace {workspace_id} has no campaign configured."
        raise ValueError(msg)
    now = datetime.now(UTC)
    return db.create_run(
        conn,
        workspace_id=workspace_id,
        campaign_id=uuid.UUID(str(camp["id"])),
        trigger="manual",
        window_start=now - timedelta(days=7),
        window_end=now,
        run_cap_usd=Decimal(str(camp.get("run_cap_usd") or "10.00")),
        code_version=_ADHOC_RUN_VERSION,
        pack_version=scheduler.workspace_pack_version(conn, workspace_id=workspace_id),
        created_by=user_id,
        status="completed",
    )


@dataclass(frozen=True)
class _StoredExternalDoc:
    """One external document of a call, as the workspace stores it now."""

    document: dict[str, Any]
    record_id: uuid.UUID
    reused: bool  # stored before this call and kept unchanged (#295)
    warnings: tuple[str, ...]  # why the title, text or facts of this entry were not stored

    @property
    def document_id(self) -> uuid.UUID:
        return uuid.UUID(str(self.document["id"]))


def _prepare_external_documents(
    documents: Sequence[dict[str, Any]],
) -> list[tuple[str, dict[str, Any]]]:
    """Check each address and pair it with its canonical form.

    Call it before the documents are written: the address check can wait on DNS.
    """
    from engine.research import canonicalize_url

    prepared: list[tuple[str, dict[str, Any]]] = []
    for spec in documents:
        url = str(spec.get("url") or "").strip()
        if url:
            safe_http.validate_safe_url(url)
        else:
            url = f"https://external.macy.local/doc/{uuid.uuid4()}"
        prepared.append((canonicalize_url(url), {**spec, "url": url}))
    return prepared


def _persist_external_doc_and_record(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    run_id: uuid.UUID,
    canonical_url: str,
    doc_spec: dict[str, Any],
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Persist an external document and its research_record row; stored rows are kept (#295)."""
    title = str(doc_spec.get("title") or "External Research Document").strip()
    published_at = doc_spec.get("published_at") or None
    summary = str(doc_spec.get("summary") or title)
    doc_row = db.upsert_document(
        conn,
        workspace_id=workspace_id,
        url=doc_spec["url"],
        canonical_url=canonical_url,
        title=title,
        published_at=published_at,
        date_status="unverified",
        fetch_status=NOT_FETCHED,
        extracted_text=summary,
        keep_existing=True,
    )
    rec_row = db.upsert_research_record(
        conn,
        workspace_id=workspace_id,
        run_id=run_id,
        document_id=uuid.UUID(str(doc_row["id"])),
        status="extracted",
        schema_version=1,
        payload={
            "headline": title,
            "url": doc_spec["url"],
            "source": str(doc_spec.get("source_name") or "external"),
            "summary": summary,
            "facts": list(doc_spec.get("facts") or []),
            "published_at": str(published_at) if published_at else None,
        },
        keep_existing=True,
    )
    return doc_row, rec_row


def _store_external_documents(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    run_id: uuid.UUID,
    prepared: Sequence[tuple[str, dict[str, Any]]],
) -> list[_StoredExternalDoc]:
    """Store prepared documents and return them in the order of the call.

    Writes go in address order, so two calls with the same addresses cannot deadlock.
    """
    stored: dict[int, _StoredExternalDoc] = {}
    seen: set[str] = set()
    for index in sorted(range(len(prepared)), key=lambda i: prepared[i][0]):
        canonical_url, spec = prepared[index]
        document, record = _persist_external_doc_and_record(
            conn,
            workspace_id=workspace_id,
            run_id=run_id,
            canonical_url=canonical_url,
            doc_spec=spec,
        )
        repeated = canonical_url in seen
        seen.add(canonical_url)
        kept_record = "same_address" if repeated else "record_kept"
        stored[index] = _StoredExternalDoc(
            document=document,
            record_id=uuid.UUID(str(record["id"])),
            reused=bool(document.get("kept_existing")) and not repeated,
            warnings=(kept_record,) if record.get("kept_existing") else (),
        )
    return [stored[i] for i in range(len(prepared))]


def _reused_documents(stored: Sequence[_StoredExternalDoc]) -> dict[str, Any]:
    """Result fields that name each older stored document a call used (#295)."""
    reused = [s for s in stored if s.reused]
    return {
        "reused_document_ids": [s.document_id for s in reused],
        "reused_documents": [
            {
                "document_id": s.document_id,
                "fetch_status": s.document["fetch_status"],
                "date_status": s.document["date_status"],
            }
            for s in reused
        ],
    }


def _ingest_entry_warnings(
    stored: Sequence[_StoredExternalDoc], scorable_record_ids: set[uuid.UUID]
) -> list[dict[str, Any]]:
    """Entries whose text was not stored, or whose record scoring leaves out."""
    return [
        {
            "index": index,
            "document_id": item.document_id,
            "record_id": item.record_id,
            "reason": reason,
        }
        for index, item in enumerate(stored)
        for reason in (
            *item.warnings,
            *(() if item.record_id in scorable_record_ids else ("not_scorable",)),
        )
    ]


def merge_duplicate_documents(
    conn: psycopg.Connection[Any] | None = None,
    *,
    workspace_id: uuid.UUID | None = None,
    apply: bool = False,
) -> dict[str, Any]:
    """Clean up documents that an older ingest stored under a non-canonical address (#330).

    An operator command, so it takes no user. It changes nothing unless `apply` is true.
    """
    from engine import document_cleanup

    if conn is not None:
        return document_cleanup.run(conn, workspace_id=workspace_id, apply=apply)
    with db.get_connection() as managed_conn:
        return document_cleanup.run(managed_conn, workspace_id=workspace_id, apply=apply)


def correct_ingested_documents(
    conn: psycopg.Connection[Any] | None = None,
    *,
    workspace_id: uuid.UUID | None = None,
    apply: bool = False,
) -> dict[str, Any]:
    """Mark documents of the ingest before #296 as not fetched and not dated by Macy (#348).

    An operator command, so it takes no user. It changes nothing unless `apply` is true.
    """
    from engine import document_cleanup

    if conn is not None:
        return document_cleanup.correct(conn, workspace_id=workspace_id, apply=apply)
    with db.get_connection() as managed_conn:
        return document_cleanup.correct(managed_conn, workspace_id=workspace_id, apply=apply)


@_authorized
def ingest_external_research(  # noqa: PLR0913
    conn: psycopg.Connection[Any] | None = None,
    *,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
    topic: str,
    documents: Sequence[dict[str, Any]],
    run_id: uuid.UUID | None = None,
) -> dict[str, Any]:
    """Persist external research documents and records into a workspace (M5-07)."""
    from engine.strategy import score

    def _exec(c: psycopg.Connection[Any]) -> dict[str, Any]:
        require_member(c, workspace_id=workspace_id, user_id=user_id)
        prepared = _prepare_external_documents(documents)
        with c.transaction():
            resolved_run_id = run_id or _create_completed_adhoc_run(
                c, workspace_id=workspace_id, user_id=user_id
            )
            stored = _store_external_documents(
                c, workspace_id=workspace_id, run_id=resolved_run_id, prepared=prepared
            )
            reused = _reused_documents(stored)
            scorable = score._fetch_verified_records_for_scoring(c, workspace_id, resolved_run_id)
            events.emit(
                c,
                workspace_id=workspace_id,
                event_type="research.ingested",
                entity_type="run",
                entity_id=resolved_run_id,
                payload={
                    "run_id": str(resolved_run_id),
                    "document_count": len({s.document_id for s in stored}),
                    "reused_document_count": len(reused["reused_document_ids"]),
                },
                actor_user_id=user_id,
            )
        return {
            "run_id": resolved_run_id,
            "topic": topic,
            "document_ids": [s.document_id for s in stored],
            "record_ids": [s.record_id for s in stored],
            **reused,
            "entry_warnings": _ingest_entry_warnings(
                stored, {uuid.UUID(str(rec["id"])) for rec in scorable}
            ),
        }

    if conn is not None:
        return _exec(conn)
    with db.get_connection() as managed_conn:
        return _exec(managed_conn)


def _ensure_external_brief(  # noqa: PLR0913
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
    draft_model: ContentDraft,
    format_slug: str,
    topic: str | None,
    primary_keyword: str | None,
    sources: Sequence[dict[str, Any]] | None,
    run_id: uuid.UUID | None,
    stored: list[_StoredExternalDoc] | None,
) -> tuple[uuid.UUID, uuid.UUID, list[_StoredExternalDoc]]:
    """Create ad-hoc run, anchor record, opportunity, and brief for external draft import.

    A caller that already has the run and stored the sources passes them, so they are used
    once (#320).
    """
    from engine.contracts import EditorialBrief

    anchor = {
        "title": f"External Draft Anchor: {draft_model.title}",
        "summary": draft_model.title,
    }
    prepared = [] if stored else _prepare_external_documents(list(sources or [anchor]))
    run_id = run_id or _create_completed_adhoc_run(conn, workspace_id=workspace_id, user_id=user_id)
    stored = stored or _store_external_documents(
        conn, workspace_id=workspace_id, run_id=run_id, prepared=prepared
    )
    opp = db.upsert_opportunity(
        conn,
        workspace_id=workspace_id,
        run_id=run_id,
        record_id=stored[0].record_id,
        scores={"external": 1},
        total=Decimal("80.00"),
        angle=topic or draft_model.title,
        funnel_stage="mofu",
        confidence="medium",
        status="approved",
        decided_by=user_id,
        decided_at=datetime.now(UTC),
    )
    # Importing a draft without a brief is the member's Gate 1 decision (ADR-034).
    events.emit(
        conn,
        workspace_id=workspace_id,
        event_type="topic.decided",
        entity_type="opportunity",
        entity_id=uuid.UUID(str(opp["id"])),
        payload={
            "opportunity_id": str(opp["id"]),
            "run_id": str(run_id),
            "decision": "approved",
            "source": "external-import",
            "brief_queued": False,
        },
        actor_user_id=user_id,
    )
    brand = db.get_current_brand_profile(conn, workspace_id=workspace_id)
    if brand is None:
        msg = f"Workspace {workspace_id} has no active brand profile."
        raise ValueError(msg)

    resolved_topic = topic or draft_model.title
    resolved_kw = primary_keyword or draft_model.title
    brief_model = EditorialBrief(
        brand_profile_id=uuid.UUID(str(brand["id"])),
        topic=resolved_topic,
        target_audience="General",
        primary_keyword=resolved_kw,
        format=format_slug,
        funnel_stage="mofu",
        angle=resolved_topic,
        outline=["Introduction"],
        cta_goal=str(draft_model.cta.get("headline") or "Saiba mais"),
    )
    brief_row = db.create_next_brief_version(
        conn,
        workspace_id=workspace_id,
        opportunity_id=uuid.UUID(str(opp["id"])),
        brand_profile_id=uuid.UUID(str(brand["id"])),
        prompt_version="external-import:v1",
        keywords=[{"keyword": resolved_kw, "role": "primary"}],
        schema_version=brief_model.schema_version,
        payload=brief_model.model_dump(mode="json"),
    )
    return uuid.UUID(str(brief_row["id"])), run_id, stored


def _store_imported_draft(  # noqa: PLR0913
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
    brief_id: uuid.UUID,
    draft_model: ContentDraft,
    revision: int,
) -> dict[str, Any]:
    """Store an imported draft revision and its draft.created event in one transaction (#298)."""
    from engine.production import writer

    claim_rows = writer.validate_draft_claim_provenance(
        draft_model, conn=conn, workspace_id=workspace_id
    )
    brief_ctx = db.get_brief_writing_context(conn, workspace_id=workspace_id, brief_id=brief_id)
    assert brief_ctx is not None  # noqa: S101 - the caller found or created the brief
    with conn.transaction():
        draft_row = db.create_next_draft_revision(
            conn,
            workspace_id=workspace_id,
            brief_id=brief_id,
            prompt_version="external-import:v1",
            schema_version=draft_model.schema_version,
            payload=draft_model.model_dump(mode="json"),
            claims=claim_rows,
            revision=revision,
        )
        writer.emit_draft_created(
            conn,
            workspace_id=workspace_id,
            draft_row=draft_row,
            brief_ctx=brief_ctx,
            draft=draft_model,
            claims_count=len(claim_rows),
            actor_user_id=user_id,
        )
    return draft_row


def _execute_import_external_draft(
    conn: psycopg.Connection[Any],
    params: dict[str, Any],
) -> dict[str, Any]:
    from engine import llm as llm_mod
    from engine.production import writer

    workspace_id: uuid.UUID = params["workspace_id"]
    user_id: uuid.UUID = params["user_id"]
    draft_model: ContentDraft = params["draft_model"]
    brief_id: uuid.UUID | None = params.get("brief_id")
    require_member(conn, workspace_id=workspace_id, user_id=user_id)
    resolved_brief_id: uuid.UUID | None = None
    resolved_run_id: uuid.UUID | None = params.get("run_id")
    stored: list[_StoredExternalDoc] = []
    if brief_id is not None:
        brief_ctx = db.get_brief_writing_context(conn, workspace_id=workspace_id, brief_id=brief_id)
        if brief_ctx is None:
            msg = f"Brief {brief_id} not found in workspace {workspace_id}"
            raise ValueError(msg)
        # The stored format, not the request's, is what the draft is evaluated with (#301).
        writer.load_stored_format_pack(
            brief_ctx["brief_payload"].get("format"),
            opportunity_id=brief_ctx["opportunity_id"],
        )
        resolved_brief_id, resolved_run_id = brief_id, uuid.UUID(str(brief_ctx["run_id"]))
    if not params.get("deterministic_only", True) and not params.get("offline"):
        # The LLM judge is paid: refuse at the monthly and run caps before any write (ADR-016).
        _execute_preflight_mcp_spend(
            conn, workspace_id=workspace_id, run_id=resolved_run_id, estimated_cost=Decimal("0")
        )
        llm_mod._resolve_llm_adapter(conn, workspace_id, None)  # refuses an app it cannot use

    if resolved_brief_id is None:
        resolved_brief_id, resolved_run_id, stored = _ensure_external_brief(
            conn,
            workspace_id=workspace_id,
            user_id=user_id,
            draft_model=draft_model,
            format_slug=str(params.get("format_slug") or "blog"),
            topic=params.get("topic"),
            primary_keyword=params.get("primary_keyword"),
            sources=params.get("sources"),
            run_id=resolved_run_id,
            stored=params.get("stored"),
        )

    latest = db.get_latest_draft_for_brief(
        conn, workspace_id=workspace_id, brief_id=resolved_brief_id
    )
    next_revision = 0 if latest is None else int(latest["revision"]) + 1
    if next_revision > writer.MAX_DRAFT_REVISION:
        msg = f"Brief {resolved_brief_id} already reached max revision {writer.MAX_DRAFT_REVISION}."
        raise writer.DraftRevisionLimitReachedError(msg)

    draft_row = _store_imported_draft(
        conn,
        workspace_id=workspace_id,
        user_id=user_id,
        brief_id=resolved_brief_id,
        draft_model=draft_model,
        revision=next_revision,
    )
    draft_id = uuid.UUID(str(draft_row["id"]))
    eval_res = _execute_evaluate_draft(
        conn,
        {
            "workspace_id": workspace_id,
            "draft_id": draft_id,
            "user_id": user_id,
            "offline": bool(params.get("offline", False)),
            "deterministic_only": bool(params.get("deterministic_only", True)),
        },
    )
    report_obj = eval_res["report"]
    return {
        "draft_id": draft_id,
        "title": draft_model.title,
        "brief_id": resolved_brief_id,
        "run_id": resolved_run_id,
        "revision": next_revision,
        "status": eval_res["draft"]["status"],
        "verdict": report_obj.verdict,
        "score": report_obj.score,
        "findings": [f.model_dump(mode="json") for f in report_obj.findings],
        **_reused_documents(stored),
    }


def _load_draft_model(
    *,
    file_path: Path | str | None = None,
    markdown_text: str | None = None,
    topic: str | None = None,
) -> ContentDraft:
    from engine.production import writer

    if file_path is not None:
        raw_md = writer.extract_file_to_markdown(file_path)
    elif markdown_text is not None:
        raw_md = markdown_text
    else:
        msg = "Either file_path or markdown_text is required."
        raise ValueError(msg)
    return writer.parse_markdown_draft(raw_md, default_title=topic)


def check_draft_stateless(  # noqa: PLR0913
    *,
    file_path: Path | str | None = None,
    markdown_text: str | None = None,
    format_slug: str = "blog",
    topic: str | None = None,
    primary_keyword: str | None = None,
    locale: str = "pt-BR",
) -> dict[str, Any]:
    """Run deterministic draft compliance + JSON-LD generation without DB or LLM (Path B)."""
    from engine.production import schema as schema_mod
    from engine.quality import evaluate as evaluate_fn

    config.require_format_pack(format_slug)
    draft_model = _load_draft_model(
        file_path=file_path,
        markdown_text=markdown_text,
        topic=topic,
    )
    resolved_kw = primary_keyword or draft_model.title
    report_obj = evaluate_fn(
        draft_model,
        format_slug=format_slug,
        deterministic_only=True,
        primary_keyword=resolved_kw,
        locale=locale,
    )
    schema_json_ld = schema_mod.generate_schema(
        "Article",
        draft=draft_model,
        locale=locale,
    )
    return {
        "stateless": True,
        "title": draft_model.title,
        "format_slug": format_slug,
        "verdict": report_obj.verdict,
        "score": report_obj.score,
        "findings": [f.model_dump(mode="json") for f in report_obj.findings],
        "schema_json_ld": schema_json_ld,
    }


@_authorized
def import_external_draft(  # noqa: PLR0913
    conn: psycopg.Connection[Any] | None = None,
    *,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
    file_path: Path | str | None = None,
    markdown_text: str | None = None,
    brief_id: uuid.UUID | None = None,
    format_slug: str = "blog",
    topic: str | None = None,
    primary_keyword: str | None = None,
    sources: Sequence[dict[str, Any]] | None = None,
    deterministic_only: bool = True,
    offline: bool = False,
) -> dict[str, Any]:
    """Import an external .md/.pdf or Markdown draft and evaluate compliance (M5-07)."""
    config.require_format_pack(format_slug)
    draft_model = _load_draft_model(
        file_path=file_path,
        markdown_text=markdown_text,
        topic=topic,
    )
    params: dict[str, Any] = {
        "workspace_id": workspace_id,
        "user_id": user_id,
        "draft_model": draft_model,
        "brief_id": brief_id,
        "format_slug": format_slug,
        "topic": topic,
        "primary_keyword": primary_keyword,
        "sources": sources,
        "deterministic_only": deterministic_only,
        "offline": offline,
    }
    if conn is not None:
        return _execute_import_external_draft(conn, params)
    with db.get_connection() as managed_conn:
        return _execute_import_external_draft(managed_conn, params)


def _persist_url_audit(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID | None,
    report: Any,
) -> uuid.UUID:
    if user_id is not None:
        _execute_require_member(conn, workspace_id=workspace_id, user_id=user_id)
    return db.insert_audit_page(conn, workspace_id=workspace_id, page=report)


@_authorized
def run_url_audit(  # noqa: PLR0913
    conn: psycopg.Connection[Any] | None = None,
    *,
    url: str,
    workspace_id: uuid.UUID | None = None,
    user_id: uuid.UUID | None = None,
    crawl_config: CrawlConfig | None = None,
    check_external: bool = False,
) -> dict[str, Any]:
    """Run a single-URL SEO + GEO audit and optionally persist to Postgres (M6-02 D4)."""
    report = _run_url_audit_core(
        url,
        crawl_config=crawl_config,
        check_external=check_external,
    )
    audit_id: uuid.UUID | None = None
    if workspace_id is not None:
        if conn is not None:
            audit_id = _persist_url_audit(
                conn, workspace_id=workspace_id, user_id=user_id, report=report
            )
        else:
            with db.get_connection() as managed_conn:
                audit_id = _persist_url_audit(
                    managed_conn, workspace_id=workspace_id, user_id=user_id, report=report
                )
    return {**report.model_dump(mode="json"), "audit_id": audit_id}


def _persist_site_crawl(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID | None,
    report: Any,
) -> uuid.UUID:
    if user_id is not None:
        _execute_require_member(conn, workspace_id=workspace_id, user_id=user_id)
    site_audit_id = db.insert_site_audit(conn, workspace_id=workspace_id, report=report)
    for page in report.pages:
        db.insert_audit_page(
            conn,
            workspace_id=workspace_id,
            site_audit_id=site_audit_id,
            page=page,
        )
    return site_audit_id


@_authorized
def run_site_crawl(  # noqa: PLR0913
    conn: psycopg.Connection[Any] | None = None,
    *,
    start_url: str,
    config: CrawlConfig | None = None,
    workspace_id: uuid.UUID | None = None,
    user_id: uuid.UUID | None = None,
    sitemap_url: str | None = None,
) -> dict[str, Any]:
    """Run a bounded site crawl and optionally persist summary + page audits (M6-02 D4)."""
    report = _run_site_crawl_core(start_url, config=config, sitemap_url=sitemap_url)
    site_audit_id: uuid.UUID | None = None
    if workspace_id is not None:
        if conn is not None:
            site_audit_id = _persist_site_crawl(
                conn, workspace_id=workspace_id, user_id=user_id, report=report
            )
        else:
            with db.get_connection() as managed_conn:
                site_audit_id = _persist_site_crawl(
                    managed_conn, workspace_id=workspace_id, user_id=user_id, report=report
                )
    return {**report.model_dump(mode="json"), "site_audit_id": site_audit_id}


def set_local_password(
    conn: psycopg.Connection[Any] | None = None,
    *,
    user_id: uuid.UUID,
    password: str,
) -> bool:
    """Hash and persist a PBKDF2-HMAC-SHA256 local password; end the user's sessions (H1-06)."""
    pw_hash = passwords.hash_password(password)

    def _run(c: psycopg.Connection[Any]) -> bool:
        with c.transaction():
            db.revoke_user_sessions(c, user_id=user_id, now=datetime.now(UTC))
            return db.set_user_password_hash(c, user_id=user_id, password_hash=pw_hash)

    if conn is not None:
        return _run(conn)
    with db.get_connection() as managed_conn:
        return _run(managed_conn)


SESSION_TTL = timedelta(days=1)


def create_user_session(conn: psycopg.Connection[Any] | None = None, *, user_id: uuid.UUID) -> str:
    """Start a revocable Studio session; return the opaque cookie value (ADR-040, H1-06)."""
    raw = f"macy_sess_{secrets.token_urlsafe(32)}"
    expires_at = datetime.now(UTC) + SESSION_TTL

    def _run(c: psycopg.Connection[Any]) -> str:
        with c.transaction():
            db.insert_user_session(
                c, user_id=user_id, token_hash=_hash_invite_token(raw), expires_at=expires_at
            )
        return raw

    if conn is not None:
        return _run(conn)
    with db.get_connection() as managed_conn:
        return _run(managed_conn)


def resolve_user_session(
    conn: psycopg.Connection[Any] | None = None, *, raw_token: str | None
) -> dict[str, Any] | None:
    """Return `{user_id, email, ui_locale}` for an active session cookie, else None."""
    if not raw_token:
        return None
    token_hash = _hash_invite_token(raw_token)
    now = datetime.now(UTC)
    if conn is not None:
        row = db.get_session_user(conn, token_hash=token_hash, now=now)
    else:
        with db.get_connection() as managed_conn:
            row = db.get_session_user(managed_conn, token_hash=token_hash, now=now)
    if row is None:
        return None
    return {
        "user_id": uuid.UUID(str(row["user_id"])),
        "email": str(row["email"]),
        "ui_locale": str(row["ui_locale"]),
    }


def end_user_session(conn: psycopg.Connection[Any] | None = None, *, raw_token: str) -> None:
    """Revoke one Studio session (sign-out)."""
    token_hash = _hash_invite_token(raw_token)

    def _run(c: psycopg.Connection[Any]) -> None:
        with c.transaction():
            db.revoke_user_sessions(c, token_hash=token_hash, now=datetime.now(UTC))

    if conn is not None:
        _run(conn)
        return
    with db.get_connection() as managed_conn:
        _run(managed_conn)


def authenticate_local_user(
    conn: psycopg.Connection[Any] | None = None,
    *,
    email: str,
    password: str,
) -> dict[str, Any]:
    """Authenticate a local user with PBKDF2 verification and rate limiting (ADR-030)."""
    clean_email = email.strip().lower()
    passwords.check_local_rate_limit(clean_email)
    if conn is not None:
        row = db.get_user_auth_by_email(conn, email=clean_email)
    else:
        with db.get_connection() as managed_conn:
            row = db.get_user_auth_by_email(managed_conn, email=clean_email)
    # The hash is slow, so an own connection is closed before it.
    verified = passwords.verify_sign_in(password, row.get("password_hash") if row else None)
    if row is None or not verified:
        passwords.record_local_login_failure(clean_email)
        msg = "Invalid email or password"
        raise passwords.AuthError(msg)
    passwords.clear_local_login_failures(clean_email)
    return {
        "user_id": row["user_id"],
        "email": row["email"],
        "name": row.get("name"),
        "ui_locale": row.get("ui_locale"),
    }


def _execute_get_enabled_capabilities(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID | None = None,
) -> list[str]:
    if user_id is not None:
        _execute_require_member(conn, workspace_id=workspace_id, user_id=user_id)
    ws_config = db.get_workspace_config(conn, workspace_id=workspace_id)
    if ws_config is None:
        msg = f"Workspace {workspace_id} not found"
        raise ValueError(msg)
    raw = ws_config.get("enabled_capabilities")
    return capabilities.normalize_enabled_capabilities(raw if isinstance(raw, list) else None)


def get_enabled_capabilities(
    conn: psycopg.Connection[Any] | None = None,
    *,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID | None = None,
) -> list[str]:
    """Return active capability slugs for a workspace (defaults to all built-in plugins)."""
    if conn is not None:
        return _execute_get_enabled_capabilities(conn, workspace_id=workspace_id, user_id=user_id)
    with db.get_connection() as managed_conn:
        return _execute_get_enabled_capabilities(
            managed_conn, workspace_id=workspace_id, user_id=user_id
        )


def _execute_set_enabled_capabilities(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
    enabled_capabilities: Sequence[str],
) -> list[str]:
    role = _execute_require_member(conn, workspace_id=workspace_id, user_id=user_id)
    if normalize_workspace_role(role) != "admin":
        msg = f"User {user_id} with role '{role}' is forbidden from updating capabilities"
        raise PermissionError(msg)
    normalized = capabilities.normalize_enabled_capabilities(enabled_capabilities)
    with conn.transaction():
        existing = db.get_workspace_config(conn, workspace_id=workspace_id, for_update=True) or {}
        raw = existing.get("enabled_capabilities")
        # Record a stored list as it is: a slug that is no longer installed must not block the
        # repair.
        previous = (
            [str(slug) for slug in raw]
            if isinstance(raw, list)
            else capabilities.normalize_enabled_capabilities(None)
        )
        db.set_workspace_config_key(
            conn, workspace_id=workspace_id, key="enabled_capabilities", value=normalized
        )
        events.emit(
            conn,
            workspace_id=workspace_id,
            event_type="workspace.capabilities_updated",
            entity_type="workspace",
            entity_id=workspace_id,
            payload={
                "before": {"enabled_capabilities": previous},
                "after": {"enabled_capabilities": normalized},
                "enabled_capabilities": normalized,
            },
            actor_user_id=user_id,
        )
    return normalized


def set_enabled_capabilities(
    conn: psycopg.Connection[Any] | None = None,
    *,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
    enabled_capabilities: Sequence[str],
) -> list[str]:
    """Persist workspace capability switchboard selection and emit audit event (ADR-029)."""
    if conn is not None:
        return _execute_set_enabled_capabilities(
            conn,
            workspace_id=workspace_id,
            user_id=user_id,
            enabled_capabilities=enabled_capabilities,
        )
    with db.get_connection() as managed_conn:
        return _execute_set_enabled_capabilities(
            managed_conn,
            workspace_id=workspace_id,
            user_id=user_id,
            enabled_capabilities=enabled_capabilities,
        )


_WORKSPACE_COLOR_RE = re.compile(r"^#[0-9a-fA-F]{6}$")


def _execute_set_workspace_color(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
    color: str | None,
) -> str | None:
    normalized: str | None = None
    if color is not None:
        if not _WORKSPACE_COLOR_RE.fullmatch(color):
            msg = "Use # and six hex digits, for example #0f766e."
            raise ValueError(msg)
        normalized = color.lower()
    with conn.transaction():
        before = db.set_workspace_color(conn, workspace_id=workspace_id, color=normalized)
        events.emit(
            conn,
            workspace_id=workspace_id,
            event_type="settings.changed",
            entity_type="workspace",
            entity_id=workspace_id,
            payload={"before": {"color": before}, "after": {"color": normalized}},
            actor_user_id=user_id,
        )
    return normalized


@_authorized
def set_workspace_color(
    conn: psycopg.Connection[Any] | None = None,
    *,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
    color: str | None,
) -> str | None:
    """Set or clear the workspace colour (`#rrggbb`) and emit an audit event."""
    with contextlib.nullcontext(conn) if conn is not None else db.get_connection() as active_conn:
        return _execute_set_workspace_color(
            active_conn, workspace_id=workspace_id, user_id=user_id, color=color
        )


def needs_first_boot_wizard(conn: psycopg.Connection[Any] | None = None) -> bool:
    """Return True when the database contains zero workspaces and needs onboarding."""
    if conn is not None:
        return len(db.list_workspaces(conn)) == 0
    with db.get_connection() as managed_conn:
        return len(db.list_workspaces(managed_conn)) == 0


def _execute_bootstrap_onboarding(
    conn: psycopg.Connection[Any],
    params: dict[str, Any],
) -> dict[str, Any]:
    with conn.transaction():
        db.lock_first_boot(conn)  # two first-boot requests cannot both see zero workspaces
        if db.list_workspaces(conn):
            msg = "Initial onboarding is disabled because a workspace already exists."
            raise PermissionError(msg)

        ws = _execute_create_workspace(
            conn,
            slug=str(params["workspace_slug"]),
            name=str(params["workspace_name"]),
            industry_pack=str(params["industry_pack"]),
            timezone=str(params["timezone"]),
        )
        ws_id = uuid.UUID(str(ws["workspace_id"]))
        owner = _execute_add_workspace_owner(
            conn,
            workspace_slug=ws["slug"],
            email=str(params["email"]),
        )
        user = owner["user"]
        user_id = uuid.UUID(str(user["user_id"]))

        password: str | None = params.get("password")
        if password is not None:
            set_local_password(conn, user_id=user_id, password=password)

        raw_caps = params.get("enabled_capabilities")
        target_caps = list(raw_caps) if raw_caps is not None else ["core-compliance", "seo-audit"]
        caps = _execute_set_enabled_capabilities(
            conn,
            workspace_id=ws_id,
            user_id=user_id,
            enabled_capabilities=target_caps,
        )
        integrations = _execute_apply_integration_preset(
            conn,
            {
                "workspace_id": ws_id,
                "user_id": user_id,
                "preset_name": str(params.get("preset_name") or "pocket_free"),
                "port_overrides": params.get("port_overrides") or {},
                "encryption_key": None,
            },
        )
        events.emit(
            conn,
            workspace_id=ws_id,
            event_type="onboarding.bootstrapped",
            entity_type="workspace",
            entity_id=ws_id,
            payload={
                "workspace_slug": ws["slug"],
                "preset": str(params.get("preset_name") or "pocket_free"),
                "enabled_capabilities": caps,
            },
            actor_user_id=user_id,
        )

    return {
        "workspace": ws,
        "user": user,
        "enabled_capabilities": caps,
        "integrations": integrations,
    }


def bootstrap_onboarding(  # noqa: PLR0913
    conn: psycopg.Connection[Any] | None = None,
    *,
    email: str,
    password: str | None = None,
    workspace_slug: str,
    workspace_name: str,
    industry_pack: str | None = None,
    timezone: str = "America/Sao_Paulo",
    enabled_capabilities: Sequence[str] | None = None,
    preset_name: str = "pocket_free",
    port_overrides: dict[str, dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Atomically provision first owner, workspace, capabilities, and integration preset."""
    resolved_pack = industry_pack or config.get_default_industry_pack()
    payload: dict[str, Any] = {
        "email": email,
        "password": password,
        "workspace_slug": workspace_slug,
        "workspace_name": workspace_name,
        "industry_pack": resolved_pack,
        "timezone": timezone,
        "enabled_capabilities": list(enabled_capabilities)
        if enabled_capabilities is not None
        else None,
        "preset_name": preset_name,
        "port_overrides": port_overrides or {},
    }
    if conn is not None:
        return _execute_bootstrap_onboarding(conn, payload)
    with db.get_connection() as managed_conn:
        return _execute_bootstrap_onboarding(managed_conn, payload)


def _execute_autoseed_from_url(
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
    site_url: str,
    timeout: float,
) -> dict[str, Any]:
    from engine.onboarding import extract_site_seed

    require_member(conn, workspace_id=workspace_id, user_id=user_id)
    extracted = extract_site_seed(site_url, timeout=timeout)
    brand_row = _execute_save_brand(
        conn,
        workspace_id=workspace_id,
        user_id=user_id,
        profile=extracted["brand_profile"],
    )
    src_meta = extracted["source"]
    source_row = _execute_save_source(
        conn,
        {
            "workspace_id": workspace_id,
            "user_id": user_id,
            "name": src_meta["name"],
            "domain": src_meta["domain"],
            "url": src_meta["url"],
            "fetch_mode": "site_search",
            "tier": 1,
            "role": "company",
            "locales": [src_meta["locale"]],
            "feed_url": None,
            "topics": [],
            "enabled": True,
            "source_id": None,
        },
    )

    sitemap_imported = 0
    try:
        sitemap_res = _execute_import_sitemap(
            conn,
            {
                "workspace_id": workspace_id,
                "sitemap_url": extracted["sitemap_url"],
                "user_id": user_id,
                "fetch_titles": False,
                "timeout": timeout,
                "is_production": None,
            },
        )
        sitemap_imported = int(sitemap_res.get("total", 0))
    except (ValueError, RuntimeError, OSError, safe_http.SafeHTTPError):
        sitemap_imported = 0

    return {
        "brand_profile": brand_row,
        "source": source_row,
        "sitemap_imported": sitemap_imported,
        "sitemap_url": extracted["sitemap_url"],
    }


@_authorized
def autoseed_from_url(
    conn: psycopg.Connection[Any] | None = None,
    *,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
    site_url: str,
    timeout: float = 10.0,
) -> dict[str, Any]:
    """Auto-seed brand, company source, and optional sitemap from a website URL (ADR-031)."""
    if conn is not None:
        return _execute_autoseed_from_url(
            conn,
            workspace_id=workspace_id,
            user_id=user_id,
            site_url=site_url,
            timeout=timeout,
        )
    with db.get_connection() as managed_conn:
        return _execute_autoseed_from_url(
            managed_conn,
            workspace_id=workspace_id,
            user_id=user_id,
            site_url=site_url,
            timeout=timeout,
        )


def render_draft_markdown(
    draft: ContentDraft | Mapping[str, Any],
    *,
    source_url_by_doc_id: Mapping[str, str] | None = None,
) -> str:
    """Serialize a ContentDraft with YAML frontmatter for portable pass-by-value handoff."""
    draft_model = draft if isinstance(draft, ContentDraft) else ContentDraft.model_validate(draft)
    dumped = draft_model.model_dump(mode="json")
    frontmatter_data: dict[str, Any] = {
        "title": dumped["title"],
        "slug": dumped["slug"],
        "meta_description": dumped["meta_description"],
        "faq": dumped["faq"],
        "cta": dumped["cta"],
        "claims": dumped["claims"],
    }
    if source_url_by_doc_id:
        frontmatter_data["source_urls"] = {
            str(doc_id): str(url) for doc_id, url in source_url_by_doc_id.items() if url
        }
    yaml_header = yaml.safe_dump(frontmatter_data, allow_unicode=True, sort_keys=False).strip()
    return f"---\n{yaml_header}\n---\n\n{draft_model.body_md.strip()}\n"


def _extract_source_url_map(
    *,
    file_path: Path | str | None,
    markdown_text: str | None,
) -> dict[str, str]:
    import frontmatter

    from engine.production import writer

    raw_md = writer.extract_file_to_markdown(file_path) if file_path is not None else markdown_text
    if not raw_md:
        return {}
    meta = dict(frontmatter.loads(raw_md).metadata or {})
    raw_map = meta.get("source_urls")
    if not isinstance(raw_map, Mapping):
        return {}
    return {str(k): str(v).strip() for k, v in raw_map.items() if str(v).strip()}


def _resolve_stateless_llm_adapter(*, offline: bool) -> LLMPort:
    """Stateless adapt runs only on the free fake LLM: no workspace for caps (ADR-016)."""
    if not offline:
        from engine.llm import UnmeteredLLMCall

        msg = (
            "Stateless adapt runs only offline: a priced LLM needs a workspace for spend caps "
            "and the usage ledger (ADR-016). Pass --offline, or adapt into a workspace."
        )
        raise UnmeteredLLMCall(msg)
    from engine.integrations.fakes import FakeLLM

    return FakeLLM()


def _rebind_claims_for_target(
    claims: Sequence[DraftClaim],
    rebind_map: Mapping[str, str],
) -> list[DraftClaim]:
    rebound: list[DraftClaim] = []
    for claim in claims:
        if claim.kind == "fact":
            mapped_id = rebind_map.get(str(claim.source_id)) if claim.source_id else None
            if mapped_id:
                rebound.append(DraftClaim(text=claim.text, kind="fact", source_id=mapped_id))
            else:
                rebound.append(DraftClaim(text=claim.text, kind="analysis", source_id=None))
        else:
            rebound.append(claim)
    return rebound


def _build_adaptation_summary(
    source_draft: ContentDraft,
    adapted_draft: ContentDraft,
    *,
    max_similarity: float,
    adapted_md: str,
) -> tuple[dict[str, Any], str]:
    from engine.quality import checks as quality_checks

    uniqueness = quality_checks.check_adaptation_uniqueness(
        source_draft,
        adapted_draft,
        max_similarity=max_similarity,
    )
    return {
        "check": uniqueness.check,
        "passed": uniqueness.passed,
        "detail": uniqueness.detail,
        **uniqueness.metadata,
        "source_slug": source_draft.slug,
        "adapted_slug": adapted_draft.slug,
    }, adapted_md


def adapt_draft_stateless(  # noqa: PLR0913
    *,
    file_path: Path | str | None = None,
    markdown_text: str | None = None,
    brand_fixture: Path | str | None = None,
    industry_pack: str | None = None,
    format_slug: str = "blog",
    primary_keyword: str | None = None,
    locale: str = "pt-BR",
    max_similarity: float = 0.65,
    deterministic_only: bool = True,
    offline: bool = True,
    model: str | None = None,
) -> dict[str, Any]:
    """Adapt an article draft to another BrandProfile/IndustryPack without PostgreSQL (ADR-034)."""
    from engine.production import rewrite as rewrite_mod
    from engine.quality import evaluate as evaluate_fn

    config.require_format_pack(format_slug)
    source_draft = _load_draft_model(file_path=file_path, markdown_text=markdown_text)
    source_urls = _extract_source_url_map(file_path=file_path, markdown_text=markdown_text)
    fixture_path = (
        config.resolve_brand_fixture_path(brand_fixture)
        if brand_fixture is not None
        else config.get_default_brand_fixture()
    )
    target_brand = BrandProfile.model_validate(config.load_brand_fixture_dict(fixture_path))
    target_industry = config.resolve_industry_pack_dict(
        industry_pack or config.get_default_industry_pack()
    )
    adapter = _resolve_stateless_llm_adapter(offline=offline)
    adapted_draft = rewrite_mod.rewrite_draft(
        source_draft,
        mode="adapt_brand",
        primary_keyword=primary_keyword or source_draft.title,
        locale=locale,
        target_brand=target_brand,
        target_industry=target_industry,
        llm_adapter=adapter,
        model=model,
    )
    adapted_md = render_draft_markdown(adapted_draft, source_url_by_doc_id=source_urls)
    uniqueness_meta, rendered_md = _build_adaptation_summary(
        source_draft,
        adapted_draft,
        max_similarity=max_similarity,
        adapted_md=adapted_md,
    )
    report_obj = evaluate_fn(
        adapted_draft,
        brand_profile=target_brand,
        format_slug=format_slug,
        deterministic_only=deterministic_only,
        primary_keyword=primary_keyword or adapted_draft.title,
        locale=locale,
        llm_adapter=adapter,
        model=model,
    )
    return {
        "stateless": True,
        "title": adapted_draft.title,
        "slug": adapted_draft.slug,
        "format_slug": format_slug,
        "verdict": report_obj.verdict,
        "score": report_obj.score,
        "findings": [f.model_dump(mode="json") for f in report_obj.findings],
        "uniqueness": uniqueness_meta,
        "adapted_markdown": rendered_md,
    }


def _adaptation_source_specs(
    source_urls: Mapping[str, str], sources: Sequence[dict[str, Any]] | None
) -> list[dict[str, Any]]:
    """The given sources, plus each address the source draft cites and they do not name."""
    doc_specs = list(sources or [])
    for idx, (_doc_id, url) in enumerate(source_urls.items(), start=1):
        if not any(str(d.get("url") or "").rstrip("/") == url.rstrip("/") for d in doc_specs):
            doc_specs.append({"title": f"Adapted Source {idx}", "url": url, "summary": url})
    return doc_specs


def _rebind_map(
    source_urls: Mapping[str, str],
    doc_specs: Sequence[dict[str, Any]],
    stored: Sequence[_StoredExternalDoc],
) -> dict[str, str]:
    """Map each source-draft document id to the document this workspace stored."""
    url_to_target_id: dict[str, str] = {}
    for spec, item in zip(doc_specs, stored, strict=True):
        spec_url = str(spec.get("url") or "").rstrip("/")
        if spec_url:
            url_to_target_id[spec_url] = str(item.document_id)
    return {
        old_id: mapped
        for old_id, raw_url in source_urls.items()
        if (mapped := url_to_target_id.get(raw_url.rstrip("/")))
    }


def _execute_adapt_draft_for_workspace(
    conn: psycopg.Connection[Any],
    params: dict[str, Any],
) -> dict[str, Any]:
    from engine.production import rewrite as rewrite_mod

    workspace_id: uuid.UUID = params["workspace_id"]
    user_id: uuid.UUID = params["user_id"]
    require_member(conn, workspace_id=workspace_id, user_id=user_id)
    ws_row = db.get_workspace(conn, workspace_id=workspace_id) or {}
    ws_cfg = ws_row.get("config") or {}
    brand_row = db.get_current_brand_profile(conn, workspace_id=workspace_id)
    if brand_row is None:
        msg = f"Workspace {workspace_id} has no active brand profile."
        raise ValueError(msg)
    if not params.get("offline"):
        # The rewrite is paid: refuse at the monthly cap before any write (ADR-016).
        _execute_preflight_mcp_spend(
            conn, workspace_id=workspace_id, run_id=None, estimated_cost=Decimal("0")
        )
    target_brand = BrandProfile.model_validate(brand_row["payload"])
    campaign_row = (
        _select_primary_campaign(db.list_campaigns(conn, workspace_id=workspace_id)) or {}
    )
    resolved_locale = str(params.get("locale") or campaign_row.get("locale") or "pt-BR")
    target_industry = config.resolve_industry_pack_dict(
        ws_cfg.get("industry_pack"),
        workspace_config=ws_cfg,
    )

    source_draft = _load_draft_model(
        file_path=params.get("file_path"),
        markdown_text=params.get("markdown_text"),
    )
    source_urls = _extract_source_url_map(
        file_path=params.get("file_path"),
        markdown_text=params.get("markdown_text"),
    )
    # A bad source address is refused here, before any spend (#330).
    doc_specs = _adaptation_source_specs(source_urls, params.get("sources"))
    prepared = _prepare_external_documents(doc_specs)
    # The rewrite records its spend against this run; source documents wait until it succeeds.
    run_id = _create_completed_adhoc_run(conn, workspace_id=workspace_id, user_id=user_id)
    offline = bool(params.get("offline", False))
    llm_adapter: Any = None
    if offline:
        from engine.integrations.fakes import FakeLLM

        llm_adapter = FakeLLM()
    adapted_raw = rewrite_mod.rewrite_draft(
        source_draft,
        mode="adapt_brand",
        primary_keyword=params.get("primary_keyword") or source_draft.title,
        locale=resolved_locale,
        target_brand=target_brand,
        target_industry=target_industry,
        llm_adapter=llm_adapter,
        workspace_id=workspace_id,
        run_id=run_id,
        conn=conn,
    )
    stored = _store_external_documents(
        conn, workspace_id=workspace_id, run_id=run_id, prepared=prepared
    )
    rebind_map = _rebind_map(source_urls, doc_specs, stored)
    rebound_claims = _rebind_claims_for_target(adapted_raw.claims, rebind_map)
    rebound_draft = adapted_raw.model_copy(update={"claims": rebound_claims})
    import_res = _execute_import_external_draft(
        conn,
        {
            "workspace_id": workspace_id,
            "user_id": user_id,
            "draft_model": rebound_draft,
            "format_slug": str(params.get("format_slug") or "blog"),
            "primary_keyword": params.get("primary_keyword") or rebound_draft.title,
            "run_id": run_id,
            "stored": stored,
            "deterministic_only": bool(params.get("deterministic_only", True)),
            "offline": offline,
        },
    )
    target_url_map = {
        new_id: source_urls[old_id]
        for old_id, new_id in rebind_map.items()
        if old_id in source_urls
    }
    uniqueness_meta, rendered_md = _build_adaptation_summary(
        source_draft,
        rebound_draft,
        max_similarity=float(params.get("max_similarity", 0.65)),
        adapted_md=render_draft_markdown(rebound_draft, source_url_by_doc_id=target_url_map),
    )
    return {
        **import_res,
        # The import step sees every source as stored, because this call stored them first.
        **_reused_documents(stored),
        "title": rebound_draft.title,
        "slug": rebound_draft.slug,
        "uniqueness": uniqueness_meta,
        "adapted_markdown": rendered_md,
    }


@_authorized
def adapt_draft_for_workspace(  # noqa: PLR0913
    conn: psycopg.Connection[Any] | None = None,
    *,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
    file_path: Path | str | None = None,
    markdown_text: str | None = None,
    format_slug: str = "blog",
    primary_keyword: str | None = None,
    locale: str | None = None,
    sources: Sequence[dict[str, Any]] | None = None,
    max_similarity: float = 0.65,
    deterministic_only: bool = True,
    offline: bool = False,
) -> dict[str, Any]:
    """Adapt a pass-by-value draft to a target workspace and stage it at Gate 2 (ADR-034)."""
    config.require_format_pack(format_slug)
    params: dict[str, Any] = {
        "workspace_id": workspace_id,
        "user_id": user_id,
        "file_path": file_path,
        "markdown_text": markdown_text,
        "format_slug": format_slug,
        "primary_keyword": primary_keyword,
        "locale": locale,
        "sources": sources,
        "max_similarity": max_similarity,
        "deterministic_only": deterministic_only,
        "offline": offline,
    }
    if conn is not None:
        return _execute_adapt_draft_for_workspace(conn, params)
    with db.get_connection() as managed_conn:
        return _execute_adapt_draft_for_workspace(managed_conn, params)
