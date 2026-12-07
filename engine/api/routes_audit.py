"""SEO & GEO URL audit endpoints for Macy Studio API (ADR-036)."""

from __future__ import annotations

import uuid
from typing import Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from engine import services
from engine.api.deps import get_current_user, require_csrf
from engine.contracts import CrawlConfig

router = APIRouter(prefix="/api/v1/audits", tags=["audits"])


class UrlAuditRequest(BaseModel):
    """Single-URL SEO + GEO audit request payload."""

    workspace_id: uuid.UUID
    url: str
    check_external: bool = False


@router.post("/url", dependencies=[Depends(require_csrf)])
def run_url_audit(
    payload: UrlAuditRequest,
    user: dict[str, Any] = Depends(get_current_user),  # noqa: B008
) -> dict[str, Any]:
    """Audit a single public URL across 7 SEO + GEO categories."""
    report = services.run_url_audit(
        workspace_id=payload.workspace_id,
        user_id=user["user_id"],
        url=payload.url,
        check_external=payload.check_external,
    )
    return {"ok": True, **report}


class CrawlRequest(BaseModel):
    """Whole-site crawl request; the free plan caps the page count (ADR-028)."""

    workspace_id: uuid.UUID
    url: str
    max_pages: int = Field(default=20, ge=1, le=200)


@router.post("/crawl", dependencies=[Depends(require_csrf)])
def run_site_crawl(
    payload: CrawlRequest,
    user: dict[str, Any] = Depends(get_current_user),  # noqa: B008
) -> dict[str, Any]:
    """Crawl a site and save the site audit."""
    return services.run_site_crawl(
        start_url=payload.url,
        config=CrawlConfig(plan="free", max_pages=payload.max_pages),
        workspace_id=payload.workspace_id,
        user_id=user["user_id"],
    )
