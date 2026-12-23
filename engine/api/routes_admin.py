"""Workspace settings endpoints: capabilities, team, campaign, brand, sources, apps (M16).

Routes add no role checks: each calls one service from `services.ACTION_ROLES` (H1-02).
"""

from __future__ import annotations

import http.client
import uuid
from typing import Any

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel

from engine import services
from engine.api.deps import get_current_user, require_csrf
from engine.api.errors import PlainAPIError
from engine.contracts import normalize_workspace_role

router = APIRouter(prefix="/api/v1", tags=["admin"])
_CSRF = [Depends(require_csrf)]


class CapabilitiesRequest(BaseModel):
    """Full list of capability slugs to keep on."""

    workspace_id: uuid.UUID
    enabled_capabilities: list[str]


class InviteRequest(BaseModel):
    """Invite an email address to the workspace with a role."""

    workspace_id: uuid.UUID
    email: str
    role: str = "editor"


class RoleRequest(BaseModel):
    """New role for a workspace member."""

    workspace_id: uuid.UUID
    role: str


@router.get("/members")
def list_members(
    workspace_id: uuid.UUID = Query(...),  # noqa: B008
    user: dict[str, Any] = Depends(get_current_user),  # noqa: B008
) -> dict[str, Any]:
    """List workspace members with roles as admin, editor, or viewer."""
    items = services.list_workspace_members(workspace_id=workspace_id, user_id=user["user_id"])
    return {"items": [{**m, "role": normalize_workspace_role(str(m["role"]))} for m in items]}


@router.put("/admin/capabilities", dependencies=_CSRF)
def set_capabilities(
    payload: CapabilitiesRequest,
    user: dict[str, Any] = Depends(get_current_user),  # noqa: B008
) -> dict[str, Any]:
    """Switch capabilities; core-compliance always stays on."""
    enabled = services.set_enabled_capabilities(
        workspace_id=payload.workspace_id,
        user_id=user["user_id"],
        enabled_capabilities=payload.enabled_capabilities,
    )
    return {"enabled_capabilities": enabled}


@router.get("/admin/invites")
def list_invites(
    workspace_id: uuid.UUID = Query(...),  # noqa: B008
    user: dict[str, Any] = Depends(get_current_user),  # noqa: B008
) -> dict[str, Any]:
    """List pending invites (no token hashes)."""
    items = services.list_workspace_invites(workspace_id=workspace_id, user_id=user["user_id"])
    return {"items": [{k: v for k, v in i.items() if k != "token_hash"} for i in items]}


@router.post("/admin/invites", status_code=201, dependencies=_CSRF)
def create_invite(
    payload: InviteRequest,
    user: dict[str, Any] = Depends(get_current_user),  # noqa: B008
) -> dict[str, Any]:
    """Create an invite; the raw token is returned once."""
    invite = services.create_workspace_invite(
        workspace_id=payload.workspace_id,
        actor_user_id=user["user_id"],
        email=payload.email,
        role=payload.role,
    )
    return {"invite": {k: v for k, v in invite.items() if k != "token_hash"}}


@router.delete("/admin/invites/{invite_id}", dependencies=_CSRF)
def revoke_invite(
    invite_id: uuid.UUID,
    workspace_id: uuid.UUID = Query(...),  # noqa: B008
    user: dict[str, Any] = Depends(get_current_user),  # noqa: B008
) -> dict[str, Any]:
    """Revoke a pending invite."""
    services.revoke_workspace_invite(
        workspace_id=workspace_id, actor_user_id=user["user_id"], invite_id=invite_id
    )
    return {"revoked": True}


@router.put("/admin/members/{member_id}/role", dependencies=_CSRF)
def set_member_role(
    member_id: uuid.UUID,
    payload: RoleRequest,
    user: dict[str, Any] = Depends(get_current_user),  # noqa: B008
) -> dict[str, Any]:
    """Change a member's role."""
    member = services.set_workspace_member_role(
        workspace_id=payload.workspace_id,
        actor_user_id=user["user_id"],
        target_user_id=member_id,
        role=payload.role,
    )
    return {"member": member}


@router.delete("/admin/members/{member_id}", dependencies=_CSRF)
def remove_member(
    member_id: uuid.UUID,
    workspace_id: uuid.UUID = Query(...),  # noqa: B008
    user: dict[str, Any] = Depends(get_current_user),  # noqa: B008
) -> dict[str, Any]:
    """Remove a member from the workspace."""
    removed = services.remove_workspace_member(
        workspace_id=workspace_id, actor_user_id=user["user_id"], target_user_id=member_id
    )
    return {"removed": removed}


class CampaignRequest(BaseModel):
    """Campaign settings; the service validates cron, caps, and scoring weights."""

    workspace_id: uuid.UUID
    locale: str
    market: str
    articles_per_week: int
    schedule_cron: str
    monthly_cap_usd: float | None
    run_cap_usd: float | None
    config: dict[str, Any] | None = None
    name: str = "Default Campaign"
    campaign_id: uuid.UUID | None = None


class BrandRequest(BaseModel):
    """Brand profile fields (voice, positioning, banned words, ...)."""

    workspace_id: uuid.UUID
    profile: dict[str, Any]


class BrandYamlRequest(BaseModel):
    """Brand profile as `.yaml` text."""

    workspace_id: uuid.UUID
    yaml_text: str


class WorkspaceColorRequest(BaseModel):
    """Per-workspace colour (`#rrggbb`), or null to reset to default."""

    workspace_id: uuid.UUID
    color: str | None  # required: only an explicit null clears it


@router.get("/campaign")
def get_campaign(
    workspace_id: uuid.UUID = Query(...),  # noqa: B008
    user: dict[str, Any] = Depends(get_current_user),  # noqa: B008
) -> dict[str, Any]:
    """Return the active campaign, or null."""
    return {
        "campaign": services.get_active_campaign(workspace_id=workspace_id, user_id=user["user_id"])
    }


@router.get("/campaign/estimate")
def estimate_campaign(  # noqa: PLR0913
    workspace_id: uuid.UUID = Query(...),  # noqa: B008
    articles_per_week: int = Query(...),
    candidate_themes_count: int = Query(10),
    research_depth: str = Query("standard"),
    image_briefs: bool = Query(True),
    user: dict[str, Any] = Depends(get_current_user),  # noqa: B008
) -> dict[str, Any]:
    """Rough monthly cost in USD at fixed rates for the Campaign form (M18-06 S11, S7)."""
    return services.estimate_campaign_cost(
        workspace_id=workspace_id,
        user_id=user["user_id"],
        articles_per_week=articles_per_week,
        candidate_themes_count=candidate_themes_count,
        research_depth=research_depth,
        image_briefs=image_briefs,
    )


@router.put("/admin/campaign", dependencies=_CSRF)
def save_campaign(
    payload: CampaignRequest,
    user: dict[str, Any] = Depends(get_current_user),  # noqa: B008
) -> dict[str, Any]:
    """Create or update the campaign."""
    fields = payload.model_dump(exclude={"workspace_id"})
    campaign = services.save_campaign(
        workspace_id=payload.workspace_id, user_id=user["user_id"], **fields
    )
    return {"campaign": campaign}


@router.get("/brand")
def get_brand(
    workspace_id: uuid.UUID = Query(...),  # noqa: B008
    user: dict[str, Any] = Depends(get_current_user),  # noqa: B008
) -> dict[str, Any]:
    """Return the current brand profile version, or null."""
    return {"brand": services.current_brand(workspace_id=workspace_id, user_id=user["user_id"])}


@router.get("/brand/yaml")
def export_brand_yaml(
    workspace_id: uuid.UUID = Query(...),  # noqa: B008
    user: dict[str, Any] = Depends(get_current_user),  # noqa: B008
) -> dict[str, str]:
    """Return the brand profile as `.yaml` text."""
    yaml_text = services.export_brand_fixture_yaml(
        workspace_id=workspace_id, user_id=user["user_id"]
    )
    return {"yaml": yaml_text}


@router.put("/admin/brand", dependencies=_CSRF)
def save_brand(
    payload: BrandRequest,
    user: dict[str, Any] = Depends(get_current_user),  # noqa: B008
) -> dict[str, Any]:
    """Save a new brand profile version."""
    brand = services.save_brand(
        workspace_id=payload.workspace_id, user_id=user["user_id"], profile=payload.profile
    )
    return {"brand": brand}


@router.put("/admin/workspace-color", dependencies=_CSRF)
def set_workspace_color(
    payload: WorkspaceColorRequest,
    user: dict[str, Any] = Depends(get_current_user),  # noqa: B008
) -> dict[str, Any]:
    """Set or clear the workspace colour (`#rrggbb`)."""
    color = services.set_workspace_color(
        workspace_id=payload.workspace_id, user_id=user["user_id"], color=payload.color
    )
    return {"color": color}


@router.post("/admin/brand/yaml", dependencies=_CSRF)
def import_brand_yaml(
    payload: BrandYamlRequest,
    user: dict[str, Any] = Depends(get_current_user),  # noqa: B008
) -> dict[str, Any]:
    """Import a brand profile from `.yaml` text."""
    brand = services.import_brand_fixture_yaml(
        workspace_id=payload.workspace_id, user_id=user["user_id"], yaml_text=payload.yaml_text
    )
    return {"brand": brand}


class SourceRequest(BaseModel):
    """Add a trusted source, or edit one when `source_id` is set."""

    workspace_id: uuid.UUID
    name: str
    domain: str
    url: str
    fetch_mode: str
    tier: int | None
    role: str | None
    locales: list[str]
    feed_url: str | None = None
    topics: list[str] | None = None
    enabled: bool | None = None
    source_id: uuid.UUID | None = None


class EnabledRequest(BaseModel):
    """Switch a source on or off."""

    workspace_id: uuid.UUID
    enabled: bool


@router.get("/sources")
def list_sources(
    workspace_id: uuid.UUID = Query(...),  # noqa: B008
    user: dict[str, Any] = Depends(get_current_user),  # noqa: B008
) -> dict[str, Any]:
    """List trusted sources for the workspace."""
    return {"items": services.list_sources(workspace_id=workspace_id, user_id=user["user_id"])}


@router.post("/admin/sources", status_code=201, dependencies=_CSRF)
def save_source(
    payload: SourceRequest,
    user: dict[str, Any] = Depends(get_current_user),  # noqa: B008
) -> dict[str, Any]:
    """Add or edit a trusted source."""
    fields = payload.model_dump(exclude={"workspace_id"})
    source = services.save_source(
        workspace_id=payload.workspace_id, user_id=user["user_id"], **fields
    )
    return {"source": source}


@router.post("/admin/sources/verify", dependencies=_CSRF)
def verify_sources(
    payload: WorkspaceRequest,
    user: dict[str, Any] = Depends(get_current_user),  # noqa: B008
) -> dict[str, Any]:
    """Check every listed source for recent dated items (Sources › Check all)."""
    items = services.verify_workspace_sources(
        workspace_id=payload.workspace_id, user_id=user["user_id"]
    )
    return {"items": items}


@router.put("/admin/sources/{source_id}/enabled", dependencies=_CSRF)
def set_source_enabled(
    source_id: uuid.UUID,
    payload: EnabledRequest,
    user: dict[str, Any] = Depends(get_current_user),  # noqa: B008
) -> dict[str, Any]:
    """Switch a trusted source on or off."""
    source = services.set_source_enabled(
        workspace_id=payload.workspace_id,
        user_id=user["user_id"],
        source_id=source_id,
        enabled=payload.enabled,
    )
    return {"source": source}


class IntegrationRequest(BaseModel):
    """App settings for one port; an empty secret keeps the saved one."""

    workspace_id: uuid.UUID
    plugin: str
    settings: dict[str, Any] = {}
    secrets: dict[str, Any] = {}


class PresetRequest(BaseModel):
    """Stack preset to apply across its ports (ADR-031)."""

    workspace_id: uuid.UUID
    preset_name: str


class InheritRequest(BaseModel):
    """Use a parent workspace's apps for one port or every inheritable port (ADR-046)."""

    workspace_id: uuid.UUID
    parent_workspace_id: uuid.UUID
    port: str | None = None
    replace_own: bool = False


class InheritClearRequest(BaseModel):
    """Stop inheriting one port, or every port when `port` is empty."""

    workspace_id: uuid.UUID
    port: str | None = None


class WorkspaceRequest(BaseModel):
    """Workspace-only payload."""

    workspace_id: uuid.UUID


def _public_integration(row: dict[str, Any]) -> dict[str, Any]:
    """Replace masked secrets with booleans so no secret text reaches the browser."""
    public = {k: v for k, v in row.items() if k != "masked_secrets"}
    public["secret_set"] = dict.fromkeys(row.get("masked_secrets") or {}, True)
    return public


@router.get("/integrations")
def list_integrations(
    workspace_id: uuid.UUID = Query(...),  # noqa: B008
    user: dict[str, Any] = Depends(get_current_user),  # noqa: B008
) -> dict[str, Any]:
    """List connected apps, the plugins per port, and the stack presets."""
    rows = services.list_integrations(workspace_id=workspace_id, user_id=user["user_id"])
    return {
        "items": [_public_integration(r) for r in rows],
        "ports": services.list_port_plugins(),
        "presets": services.list_integration_presets(),
    }


@router.put("/admin/integrations/{port}", dependencies=_CSRF)
def save_integration(
    port: str,
    payload: IntegrationRequest,
    user: dict[str, Any] = Depends(get_current_user),  # noqa: B008
) -> dict[str, Any]:
    """Save one connected app."""
    row = services.save_integration(
        workspace_id=payload.workspace_id,
        user_id=user["user_id"],
        port=port,
        plugin=payload.plugin,
        settings=payload.settings,
        secrets=payload.secrets,
    )
    return {"integration": _public_integration(row)}


@router.post("/admin/integrations/preset", dependencies=_CSRF)
def apply_integration_preset(
    payload: PresetRequest,
    user: dict[str, Any] = Depends(get_current_user),  # noqa: B008
) -> dict[str, Any]:
    """Apply a stack preset to every port it names."""
    rows = services.apply_integration_preset(
        workspace_id=payload.workspace_id,
        user_id=user["user_id"],
        preset_name=payload.preset_name,
    )
    return {"items": [_public_integration(r) for r in rows]}


@router.post("/admin/integrations/inherit", dependencies=_CSRF)
def inherit_integrations(
    payload: InheritRequest,
    user: dict[str, Any] = Depends(get_current_user),  # noqa: B008
) -> dict[str, list[str]]:
    """Link this workspace's apps to a parent workspace; secrets stay in the parent."""
    return services.set_integration_parent(
        workspace_id=payload.workspace_id,
        user_id=user["user_id"],
        parent_workspace_id=payload.parent_workspace_id,
        port=payload.port,
        replace_own=payload.replace_own,
    )


@router.post("/admin/integrations/inherit/clear", dependencies=_CSRF)
def clear_inherited_integrations(
    payload: InheritClearRequest,
    user: dict[str, Any] = Depends(get_current_user),  # noqa: B008
) -> dict[str, list[str]]:
    """Stop inheriting apps from the parent workspace."""
    ports = services.clear_integration_parent(
        workspace_id=payload.workspace_id, user_id=user["user_id"], port=payload.port
    )
    return {"ports": ports}


@router.post("/admin/integrations/{port}/test", dependencies=_CSRF)
def test_integration(
    port: str,
    payload: WorkspaceRequest,
    user: dict[str, Any] = Depends(get_current_user),  # noqa: B008
) -> dict[str, Any]:
    """Check one connected app; a failed check is a result, not an error."""
    try:
        services.test_integration(
            workspace_id=payload.workspace_id, user_id=user["user_id"], port=port
        )
    except ValueError as exc:
        return {"ok": False, "message": str(exc)}
    return {"ok": True}


class WebhookRequest(BaseModel):
    """New webhook: the address and the events to send to it."""

    workspace_id: uuid.UUID
    url: str
    event_types: list[str]
    enabled: bool = True


@router.get("/webhooks")
def list_webhooks(
    workspace_id: uuid.UUID = Query(...),  # noqa: B008
    user: dict[str, Any] = Depends(get_current_user),  # noqa: B008
) -> dict[str, Any]:
    """List webhooks without their signing secrets."""
    return {
        "items": services.list_subscriptions(workspace_id=workspace_id, user_id=user["user_id"])
    }


@router.get("/webhooks/deliveries")
def list_webhook_deliveries(
    workspace_id: uuid.UUID = Query(...),  # noqa: B008
    user: dict[str, Any] = Depends(get_current_user),  # noqa: B008
) -> dict[str, Any]:
    """List the latest webhook deliveries."""
    return {"items": services.list_deliveries(workspace_id=workspace_id, user_id=user["user_id"])}


@router.post("/admin/webhooks", status_code=201, dependencies=_CSRF)
def create_webhook(
    payload: WebhookRequest,
    user: dict[str, Any] = Depends(get_current_user),  # noqa: B008
) -> dict[str, Any]:
    """Add a webhook; the signing secret shows only in this response."""
    created = services.save_subscription(
        workspace_id=payload.workspace_id,
        user_id=user["user_id"],
        url=payload.url,
        event_types=payload.event_types,
        enabled=payload.enabled,
    )
    secret = created.pop("secret")
    return {"subscription": created, "secret": secret}


@router.delete("/admin/webhooks/{subscription_id}", dependencies=_CSRF)
def delete_webhook(
    subscription_id: uuid.UUID,
    workspace_id: uuid.UUID = Query(...),  # noqa: B008
    user: dict[str, Any] = Depends(get_current_user),  # noqa: B008
) -> dict[str, Any]:
    """Delete a webhook and its delivery history."""
    return {
        "deleted": services.delete_subscription(
            workspace_id=workspace_id, subscription_id=subscription_id, user_id=user["user_id"]
        )
    }


@router.post("/admin/webhooks/{subscription_id}/deliveries/{event_id}/resend", dependencies=_CSRF)
def resend_webhook_delivery(
    subscription_id: uuid.UUID,
    event_id: uuid.UUID,
    payload: WorkspaceRequest,
    user: dict[str, Any] = Depends(get_current_user),  # noqa: B008
) -> dict[str, Any]:
    """Send one delivery again now."""
    return services.resend(
        workspace_id=payload.workspace_id,
        subscription_id=subscription_id,
        event_id=event_id,
        user_id=user["user_id"],
        execute_immediately=True,
    )


class SitemapImportRequest(BaseModel):
    """Sitemap of the workspace's own site; the server always fetches it in production mode."""

    workspace_id: uuid.UUID
    url: str
    fetch_titles: bool = False


# The publisher's raw response and error text stay on the server.
_PUBLICATION_FIELDS = (
    "id",
    "draft_id",
    "destination",
    "mode",
    "status",
    "url",
    "title",
    "published_at",
)


@router.get("/publications")
def list_publications(
    workspace_id: uuid.UUID = Query(...),  # noqa: B008
    user: dict[str, Any] = Depends(get_current_user),  # noqa: B008
) -> dict[str, Any]:
    """List the posts already published, so ideas skip them (F08 AC3)."""
    rows = services.list_publications(workspace_id=workspace_id, user_id=user["user_id"])
    return {
        "items": [{key: row[key] for key in _PUBLICATION_FIELDS} for row in rows],
        "total": rows[0]["total"] if rows else 0,
    }


@router.post("/admin/publications/import-sitemap", dependencies=_CSRF)
def import_sitemap(
    payload: SitemapImportRequest,
    user: dict[str, Any] = Depends(get_current_user),  # noqa: B008
) -> dict[str, Any]:
    """Import a sitemap's posts. Production mode: HTTPS only, no private hosts, no local files."""
    try:
        return services.import_sitemap(
            workspace_id=payload.workspace_id,
            user_id=user["user_id"],
            sitemap_url=payload.url,
            fetch_titles=payload.fetch_titles,
            is_production=True,
        )
    except PermissionError:
        raise
    # OSError covers URLError, timeouts and dropped connections.
    except (RuntimeError, OSError, http.client.HTTPException) as exc:
        raise PlainAPIError(
            status_code=502,
            code="SITEMAP_FETCH_FAILED",
            user_message="Macy could not read that sitemap.",
            recovery_hint="Check that the address opens in a browser, then try again.",
        ) from exc
