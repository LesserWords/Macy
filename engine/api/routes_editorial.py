"""Capabilities, Home hub, Content Ideas, and Drafts REST endpoints (ADR-036)."""

from __future__ import annotations

import uuid
from typing import Any

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel

from engine import capabilities, services
from engine.api.deps import get_current_user, require_csrf

router = APIRouter(prefix="/api/v1", tags=["editorial"])


class DecisionRequest(BaseModel):
    """Gate 1 or Gate 2 decision payload."""

    workspace_id: uuid.UUID
    decision: str
    note: str | None = None


@router.get("/capabilities")
def get_capabilities(
    workspace_id: uuid.UUID = Query(...),  # noqa: B008
    user: dict[str, Any] = Depends(get_current_user),  # noqa: B008
) -> dict[str, Any]:
    """Return enabled and available capabilities for the workspace."""
    services.get_workspace_for_member(workspace_id=workspace_id, user_id=user["user_id"])
    enabled = services.get_enabled_capabilities(workspace_id=workspace_id)
    available = [
        {
            "slug": cap.slug,
            "title_msgid": cap.title_msgid,
            "always_enabled": cap.always_enabled,
            "default_enabled": cap.default_enabled,
        }
        for cap in capabilities.discover_capabilities().values()
    ]
    return {
        "workspace_id": str(workspace_id),
        "enabled_capabilities": enabled,
        "available_capabilities": available,
    }


@router.get("/home")
def get_home(
    workspace_id: uuid.UUID = Query(...),  # noqa: B008
    user: dict[str, Any] = Depends(get_current_user),  # noqa: B008
) -> dict[str, Any]:
    """Return Home hub summary (workspace, status, budget, and enabled capabilities)."""
    ws = services.get_workspace_for_member(workspace_id=workspace_id, user_id=user["user_id"])
    status = services.get_workspace_status(workspace_id=workspace_id, user_id=user["user_id"])
    enabled = services.get_enabled_capabilities(workspace_id=workspace_id)
    return {
        "workspace": ws,
        "status": status,
        "enabled_capabilities": enabled,
    }


@router.get("/ideas")
def list_ideas(
    workspace_id: uuid.UUID = Query(...),  # noqa: B008
    limit: int = Query(default=30, ge=1, le=50),
    user: dict[str, Any] = Depends(get_current_user),  # noqa: B008
) -> dict[str, Any]:
    """List scored content ideas awaiting Gate 1 approval."""
    items = services.list_topics_for_approval(
        workspace_id=workspace_id,
        user_id=user["user_id"],
        limit=limit,
    )
    return {"items": items}


@router.post("/ideas/{opportunity_id}/decide", dependencies=[Depends(require_csrf)])
def decide_idea(
    opportunity_id: uuid.UUID,
    payload: DecisionRequest,
    user: dict[str, Any] = Depends(get_current_user),  # noqa: B008
) -> dict[str, Any]:
    """Approve or skip a scored content idea at Gate 1."""
    return services.decide_topic(
        workspace_id=payload.workspace_id,
        opportunity_id=opportunity_id,
        decision=payload.decision,
        user_id=user["user_id"],
        note=payload.note,
    )


@router.get("/drafts")
def list_drafts(
    workspace_id: uuid.UUID = Query(...),  # noqa: B008
    limit: int = Query(default=30, ge=1, le=50),
    user: dict[str, Any] = Depends(get_current_user),  # noqa: B008
) -> dict[str, Any]:
    """List evaluated drafts awaiting Gate 2 review."""
    items = services.list_draft_reviews(
        workspace_id=workspace_id,
        user_id=user["user_id"],
    )
    return {"items": items[:limit]}


@router.post("/drafts/{draft_id}/decide", dependencies=[Depends(require_csrf)])
def decide_draft(
    draft_id: uuid.UUID,
    payload: DecisionRequest,
    user: dict[str, Any] = Depends(get_current_user),  # noqa: B008
) -> dict[str, Any]:
    """Approve or decline a draft at Gate 2."""
    return services.decide_draft(
        workspace_id=payload.workspace_id,
        draft_id=draft_id,
        decision=payload.decision,
        user_id=user["user_id"],
        note=payload.note,
    )
