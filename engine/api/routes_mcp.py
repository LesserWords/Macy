"""Per-user MCP Personal Access Token endpoints for Macy Studio API (ADR-038)."""

from __future__ import annotations

import uuid
from typing import Any

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel

from engine import services
from engine.api.deps import get_current_user, require_csrf

router = APIRouter(prefix="/api/v1/mcp", tags=["mcp"])


class CreatePatRequest(BaseModel):
    """Create per-user MCP PAT request payload."""

    workspace_id: uuid.UUID
    name: str
    expires_in_days: int | None = None


@router.get("/connect")
def connect_info(request: Request) -> dict[str, str | None]:
    """Public MCP URL for the Connect AI drawer; None without a public origin (ADR-041 §5)."""
    issuer: str | None = request.app.state.issuer
    return {"mcp_url": f"{issuer}/mcp" if issuer else None}


@router.get("/tokens")
def list_tokens(
    workspace_id: uuid.UUID = Query(...),  # noqa: B008
    user: dict[str, Any] = Depends(get_current_user),  # noqa: B008
) -> dict[str, Any]:
    """List the caller's MCP personal access tokens for a workspace."""
    items = services.list_user_mcp_tokens(
        workspace_id=workspace_id,
        user_id=user["user_id"],
    )
    return {"items": items}


@router.post("/tokens", status_code=201, dependencies=[Depends(require_csrf)])
def create_token(
    payload: CreatePatRequest,
    user: dict[str, Any] = Depends(get_current_user),  # noqa: B008
) -> dict[str, Any]:
    """Issue a new per-user macy_pat_... token (secret returned once)."""
    created = services.create_user_mcp_token(
        workspace_id=payload.workspace_id,
        user_id=user["user_id"],
        name=payload.name,
        actor_user_id=user["user_id"],
        expires_in_days=payload.expires_in_days,
    )
    return {"token": created}


@router.delete("/tokens/{token_id}", dependencies=[Depends(require_csrf)])
def revoke_token(
    token_id: uuid.UUID,
    workspace_id: uuid.UUID = Query(...),  # noqa: B008
    user: dict[str, Any] = Depends(get_current_user),  # noqa: B008
) -> dict[str, Any]:
    """Revoke a per-user MCP token immediately."""
    revoked = services.revoke_user_mcp_token(
        workspace_id=workspace_id,
        token_id=token_id,
        actor_user_id=user["user_id"],
    )
    return {"revoked": revoked}
