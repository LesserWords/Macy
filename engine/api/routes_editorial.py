"""Capabilities, Home hub, Content Ideas, and Drafts REST endpoints (ADR-036)."""

from __future__ import annotations

import os
import uuid
from decimal import Decimal
from typing import Any, Literal

from fastapi import APIRouter, Depends, Path, Query
from pydantic import BaseModel, ConfigDict, Field, model_validator

from engine import capabilities, services
from engine.api.deps import PUBLICATION_FIELDS, get_current_user, require_csrf
from engine.contracts import MAX_DRAFT_CHARS, ResearchDepth

router = APIRouter(prefix="/api/v1", tags=["editorial"])

_MICRO_USD = Decimal("0.000001")


class DecisionRequest(BaseModel):
    """Gate 1 or Gate 2 decision payload."""

    workspace_id: uuid.UUID
    decision: str
    note: str | None = Field(default=None, max_length=2000)


class BriefOptions(BaseModel):
    """Brief settings chosen with a Gate 1 approval; unset keys keep the defaults."""

    research_depth: ResearchDepth | None = None
    format_slug: Literal["blog-short", "blog", "blog-long"] | None = None
    funnel_stage: Literal["tofu", "mofu", "bofu"] | None = None


class IdeaDecisionRequest(DecisionRequest):
    """Gate 1 decision with optional brief options."""

    brief_options: BriefOptions = Field(default_factory=BriefOptions)


class RejectRestRequest(BaseModel):
    """Skip the ideas of one run that still await a decision."""

    workspace_id: uuid.UUID
    run_id: uuid.UUID
    opportunity_ids: list[uuid.UUID] | None = None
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
    status = services.get_workspace_status(
        workspace_id=workspace_id, user_id=user["user_id"], latest_drafts_only=True
    )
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
    payload: IdeaDecisionRequest,
    user: dict[str, Any] = Depends(get_current_user),  # noqa: B008
) -> dict[str, Any]:
    """Approve or skip a scored content idea at Gate 1; an approval creates the brief."""
    ws_id, user_id = payload.workspace_id, user["user_id"]
    result = services.decide_topic(
        workspace_id=ws_id,
        opportunity_id=opportunity_id,
        decision=payload.decision,
        user_id=user_id,
        note=payload.note,
    )
    if result.get("status") != "approved":
        return result
    if services.current_brand(workspace_id=ws_id, user_id=user_id) is None:
        return result
    try:
        brief = services.generate_brief(
            workspace_id=ws_id,
            opportunity_id=opportunity_id,
            user_id=user_id,
            offline=_offline_brief(ws_id, user_id),
            **payload.brief_options.model_dump(exclude_none=True),
        )
    except Exception as exc:  # noqa: BLE001 - the approval stands, as in the Weekly Report
        return {**result, "brief_error": str(exc)}
    return {**result, "brief_id": brief["id"]}


@router.post("/ideas/reject-rest", dependencies=[Depends(require_csrf)])
def reject_rest_ideas(
    payload: RejectRestRequest,
    user: dict[str, Any] = Depends(get_current_user),  # noqa: B008
) -> dict[str, Any]:
    """Skip the ideas of one run that still await a decision (ADR-035), one event per idea."""
    return services.bulk_reject_topics(
        workspace_id=payload.workspace_id,
        run_id=payload.run_id,
        user_id=user["user_id"],
        opportunity_ids=payload.opportunity_ids,
        note=payload.note,
    )


def _offline_brief(workspace_id: uuid.UUID, user_id: uuid.UUID) -> bool:
    """Write deterministic briefs only in tests without an LLM."""
    if os.getenv("APP_ENV") != "test":
        return False
    configured = services.list_integrations(workspace_id=workspace_id, user_id=user_id)
    has_llm = any(r.get("port") == "llm" for r in configured) or os.getenv("OPENROUTER_API_KEY")
    return not has_llm


class RunRequest(BaseModel):
    """Start a run for the active campaign; the service bounds the optional overrides."""

    workspace_id: uuid.UUID
    candidate_themes_count: int | None = None
    research_depth: str | None = None
    window_days: int = 7


class RerunRequest(BaseModel):
    """Re-run one stage of a failed or blocked run."""

    workspace_id: uuid.UUID
    stage: str


@router.get("/runs")
def list_runs(
    workspace_id: uuid.UUID = Query(...),  # noqa: B008
    user: dict[str, Any] = Depends(get_current_user),  # noqa: B008
) -> dict[str, Any]:
    """List the workspace run history, newest first."""
    return {"items": services.list_runs(workspace_id=workspace_id, user_id=user["user_id"])}


@router.post("/runs", status_code=201, dependencies=[Depends(require_csrf)])
def start_run(
    payload: RunRequest,
    user: dict[str, Any] = Depends(get_current_user),  # noqa: B008
) -> dict[str, Any]:
    """Queue a manual run for the active campaign."""
    ws_id, user_id = payload.workspace_id, user["user_id"]
    campaign = services.get_active_campaign(workspace_id=ws_id, user_id=user_id)
    if campaign is None:
        msg = "Set up a campaign in Settings before you start a run."
        raise ValueError(msg)
    run_id = services.run_now(
        workspace_id=ws_id,
        campaign_id=campaign["id"],
        user_id=user_id,
        candidate_themes_count=payload.candidate_themes_count,
        research_depth=payload.research_depth,
        window_days=payload.window_days,
    )
    return {"run_id": run_id}


@router.post("/runs/{run_id}/rerun", dependencies=[Depends(require_csrf)])
def rerun_run_stage(
    run_id: uuid.UUID,
    payload: RerunRequest,
    user: dict[str, Any] = Depends(get_current_user),  # noqa: B008
) -> dict[str, Any]:
    """Re-run one stage of a failed or blocked run (F18 AC3)."""
    return services.rerun_stage(
        workspace_id=payload.workspace_id,
        run_id=run_id,
        user_id=user["user_id"],
        stage=payload.stage,
    )


_DRAFT_ITEM_FIELDS = (
    "id",
    "status",
    "created_at",
    "decided_at",
    "publication_mode",
    "publication_destination",
)


def _draft_item(row: dict[str, Any]) -> dict[str, Any]:
    return {**{key: row[key] for key in _DRAFT_ITEM_FIELDS}, "payload": {"title": row["title"]}}


@router.get("/drafts")
def list_drafts(
    workspace_id: uuid.UUID = Query(...),  # noqa: B008
    limit: int = Query(default=50, ge=1, le=10_000),
    user: dict[str, Any] = Depends(get_current_user),  # noqa: B008
) -> dict[str, Any]:
    """List the latest draft of each idea in every status, ``limit`` drafts and list fields only."""
    page = services.list_draft_queue(
        workspace_id=workspace_id, user_id=user["user_id"], limit=limit
    )
    return {
        "items": [_draft_item(row) for row in page["items"]],
        "heads": [_draft_item(row) for row in page["heads"]],
        "total": page["total"],
        "counts": page["counts"],
    }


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


class WorkspaceRequest(BaseModel):
    """Payload naming the workspace for a draft action."""

    workspace_id: uuid.UUID


AiActionKind = Literal[
    "apply_findings",
    "change_request",
    "improve",
    "simplify",
    "seo_optimize",
    "adapt_brand",
    "image_prompt",
]


class AiActionMeta(BaseModel):
    """The Send to AI action an accepted edit came from, as the client reports it (ADR-047)."""

    kind: AiActionKind
    target: Literal["integrated", "local", "chat"]


class DraftEditRequest(WorkspaceRequest):
    """Inline Draft Studio edit; omitted fields stay unchanged.

    `base_body_sha256` is the hash of the body an AI action read: the edit is refused when
    the saved body changed since, so Accept never overwrites another editor.
    """

    title: str | None = Field(default=None, max_length=300)
    meta_description: str | None = Field(default=None, max_length=500)
    body_md: str | None = Field(default=None, max_length=MAX_DRAFT_CHARS)
    base_body_sha256: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    ai_action: AiActionMeta | None = None


class CheckRequest(WorkspaceRequest):
    """Quality check; `deterministic_only` skips the paid LLM rubric (Quick check)."""

    deterministic_only: bool = False


class VerifyClaimsRequest(WorkspaceRequest):
    """Re-verify claims; `preview` returns the claim count and rough cost without running."""

    preview: bool = False


class AiActionPassage(BaseModel):
    """Passage as the reader sees it; `occurrence` picks the copy when it repeats (ADR-048)."""

    text: str = Field(min_length=1, max_length=2_000)
    occurrence: int = Field(default=0, ge=0, le=10_000)


class AiActionFindingRef(BaseModel):
    """A stored quality or review finding, by its position in GET /drafts/{id}."""

    source: Literal["quality", "review"]
    index: int = Field(ge=0, le=1_000)


class AiActionRequest(WorkspaceRequest):
    """Send to AI action on the saved draft (ADR-047); brief kinds have their own route."""

    kind: AiActionKind
    instructions: str | None = Field(default=None, max_length=4_000)
    passage: AiActionPassage | None = None
    findings: list[AiActionFindingRef] = Field(default_factory=list, max_length=50)
    slot_id: str | None = Field(default=None, pattern=r"^[a-z0-9-]{1,32}$")


class AcceptProposalRequest(WorkspaceRequest):
    """Accept a stored AI proposal; `confirm_stale` applies it over a changed draft."""

    confirm_stale: bool = False


class AiActionRunRequest(AiActionRequest):
    """Run on the server (`local` needs `llm_local`); chat runs in the member's app."""

    target: Literal["integrated", "local"]
    confirm_unknown_cost: bool = False


class ImageSlotRequest(WorkspaceRequest):
    """One image slot change: a delivered asset, or its alt text or prompt (ADR-048)."""

    asset_url: str | None = Field(default=None, max_length=2_048)
    alt_text: str | None = Field(default=None, max_length=500)
    prompt: str | None = Field(default=None, max_length=4_000)
    ai_action: AiActionMeta | None = None
    base_prompt_sha256: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")


def _draft_view(draft: dict[str, Any]) -> dict[str, Any]:
    payload = draft["payload"]
    return {
        "id": draft["id"],
        "revision": draft["revision"],
        "status": draft["status"],
        "decision_note": draft.get("decision_note"),
        **{key: payload.get(key, "") for key in ("title", "meta_description", "slug", "body_md")},
        "image_slots": payload.get("image_slots") or [],
    }


def _bundle(workspace_id: uuid.UUID, draft_id: uuid.UUID, user: dict[str, Any]) -> dict[str, Any]:
    return services.get_draft_review_bundle(
        workspace_id=workspace_id, draft_id=draft_id, user_id=user["user_id"]
    )


def _publication_view(row: dict[str, Any] | None) -> dict[str, Any] | None:
    """The publication fields Studio reads; the publisher's raw response and error stay out."""
    if row is None:
        return None
    # The list's fields, without `draft_id`: the caller asked for this draft.
    return {k: row[k] for k in PUBLICATION_FIELDS if k != "draft_id"}


@router.get("/drafts/{draft_id}")
def get_draft_studio(
    draft_id: uuid.UUID,
    workspace_id: uuid.UUID = Query(...),  # noqa: B008
    user: dict[str, Any] = Depends(get_current_user),  # noqa: B008
) -> dict[str, Any]:
    """Draft Studio view: editable fields (no frontmatter), sources, checklist, publish state."""
    bundle = _bundle(workspace_id, draft_id, user)
    report = bundle["quality_report"] or {}
    review = bundle["review_report"]
    return {
        "draft": _draft_view(bundle["draft"]),
        "claims": bundle["claims"],
        "checklist": {
            "verdict": report.get("verdict"),
            "score": report.get("score"),
            "checks": report.get("checks") or {},
            "findings": report.get("findings") or [],
        },
        "review": review and {k: review[k] for k in ("verdict", "human_input_notes", "findings")},
        "publication": _publication_view(bundle["publication"]),
        # Draft mode and live can both exist, one per destination (#308).
        "publications": [_publication_view(row) for row in bundle["publications"]],
        "has_publisher": bundle["has_publisher"],
        "brief": services.get_draft_brief_ref(
            workspace_id=workspace_id, draft_id=draft_id, user_id=user["user_id"]
        ),
        "has_llm_local": bundle["has_llm_local"],
        "cost": {
            "run_usd": str(bundle["total_run_cost_usd"].quantize(_MICRO_USD)),
            "draft_usd": str(bundle["draft_cost_usd"].quantize(_MICRO_USD)),
        },
    }


@router.patch("/drafts/{draft_id}", dependencies=[Depends(require_csrf)])
def edit_draft(
    draft_id: uuid.UUID,
    payload: DraftEditRequest,
    user: dict[str, Any] = Depends(get_current_user),  # noqa: B008
) -> dict[str, Any]:
    """Save inline edits; the draft must pass the quality check again."""
    changes = payload.model_dump(
        exclude={"workspace_id", "base_body_sha256", "ai_action"}, exclude_none=True
    )
    draft = services.edit_draft(
        workspace_id=payload.workspace_id,
        draft_id=draft_id,
        user_id=user["user_id"],
        changes=changes,
        expected_body_sha256=payload.base_body_sha256,
        ai_action=payload.ai_action.model_dump() if payload.ai_action else None,
    )
    return {"draft": _draft_view(draft)}


@router.put("/drafts/{draft_id}/image-slots/{slot_id}", dependencies=[Depends(require_csrf)])
def set_image_slot(
    draft_id: uuid.UUID,
    payload: ImageSlotRequest,
    slot_id: str = Path(pattern=r"^[a-z0-9-]{1,32}$"),
    user: dict[str, Any] = Depends(get_current_user),  # noqa: B008
) -> dict[str, Any]:
    """Deliver an image asset or edit a slot's text; only this route changes slots."""
    draft = services.update_image_slot(
        workspace_id=payload.workspace_id,
        draft_id=draft_id,
        user_id=user["user_id"],
        slot_id=slot_id,
        **payload.model_dump(exclude={"workspace_id"}),
    )
    return {"draft": _draft_view(draft)}


@router.get("/drafts/{draft_id}/ai-proposals")
def list_ai_proposals(
    draft_id: uuid.UUID,
    workspace_id: uuid.UUID = Query(...),  # noqa: B008
    user: dict[str, Any] = Depends(get_current_user),  # noqa: B008
) -> dict[str, Any]:
    """Pending AI proposals from an open chat, each marked stale or current."""
    proposals = services.list_ai_proposals(
        workspace_id=workspace_id, draft_id=draft_id, user_id=user["user_id"]
    )
    return {"proposals": proposals}


@router.post(
    "/drafts/{draft_id}/ai-proposals/{proposal_id}/accept", dependencies=[Depends(require_csrf)]
)
def accept_ai_proposal(
    draft_id: uuid.UUID,
    proposal_id: uuid.UUID,
    payload: AcceptProposalRequest,
    user: dict[str, Any] = Depends(get_current_user),  # noqa: B008
) -> dict[str, Any]:
    """Apply a proposal once through the inline edit; the draft needs a new check."""
    draft = services.accept_ai_proposal(
        workspace_id=payload.workspace_id,
        draft_id=draft_id,
        user_id=user["user_id"],
        proposal_id=proposal_id,
        confirm_stale=payload.confirm_stale,
    )
    return {"draft": _draft_view(draft)}


@router.post(
    "/drafts/{draft_id}/ai-proposals/{proposal_id}/discard", dependencies=[Depends(require_csrf)]
)
def discard_ai_proposal(
    draft_id: uuid.UUID,
    proposal_id: uuid.UUID,
    payload: WorkspaceRequest,
    user: dict[str, Any] = Depends(get_current_user),  # noqa: B008
) -> dict[str, Any]:
    """Drop a proposal without touching the draft."""
    return services.discard_ai_proposal(
        workspace_id=payload.workspace_id,
        draft_id=draft_id,
        user_id=user["user_id"],
        proposal_id=proposal_id,
    )


@router.post("/drafts/{draft_id}/check", dependencies=[Depends(require_csrf)])
def check_draft(
    draft_id: uuid.UUID,
    payload: CheckRequest,
    user: dict[str, Any] = Depends(get_current_user),  # noqa: B008
) -> dict[str, Any]:
    """Run the quality check on an edited draft; Quick check runs only the free checks."""
    return services.evaluate_draft(
        workspace_id=payload.workspace_id,
        draft_id=draft_id,
        user_id=user["user_id"],
        deterministic_only=payload.deterministic_only,
    )


@router.post("/drafts/{draft_id}/verify-claims", dependencies=[Depends(require_csrf)])
def verify_draft_claims(
    draft_id: uuid.UUID,
    payload: VerifyClaimsRequest,
    user: dict[str, Any] = Depends(get_current_user),  # noqa: B008
) -> dict[str, Any]:
    """Re-verify the draft's claims against their sources, or preview the count and cost."""
    action = services.preview_verify_claims if payload.preview else services.verify_claims
    return action(workspace_id=payload.workspace_id, draft_id=draft_id, user_id=user["user_id"])


@router.post("/drafts/{draft_id}/ai-actions/preview", dependencies=[Depends(require_csrf)])
def preview_ai_action(
    draft_id: uuid.UUID,
    payload: AiActionRequest,
    user: dict[str, Any] = Depends(get_current_user),  # noqa: B008
) -> dict[str, Any]:
    """Prompt, estimate and budget for a Send to AI action; no LLM call, any member."""
    return services.build_ai_action(
        workspace_id=payload.workspace_id,
        draft_id=draft_id,
        user_id=user["user_id"],
        kind=payload.kind,
        instructions=payload.instructions,
        passage=payload.passage.model_dump() if payload.passage else None,
        findings=[ref.model_dump() for ref in payload.findings],
        slot_id=payload.slot_id,
    )


@router.post("/drafts/{draft_id}/ai-actions", dependencies=[Depends(require_csrf)])
def run_ai_action(
    draft_id: uuid.UUID,
    payload: AiActionRunRequest,
    user: dict[str, Any] = Depends(get_current_user),  # noqa: B008
) -> dict[str, Any]:
    """Run a Send to AI action and return the proposal; the draft changes only on Accept."""
    return services.run_ai_action(
        workspace_id=payload.workspace_id,
        draft_id=draft_id,
        user_id=user["user_id"],
        kind=payload.kind,
        target=payload.target,
        instructions=payload.instructions,
        passage=payload.passage.model_dump() if payload.passage else None,
        findings=[ref.model_dump() for ref in payload.findings],
        confirm_unknown_cost=payload.confirm_unknown_cost,
        slot_id=payload.slot_id,
    )


class BriefActionRequest(WorkspaceRequest):
    """Send to AI on the latest brief version: regenerate at a depth, or revise with notes."""

    kind: Literal["regenerate_brief", "revise_brief"]
    instructions: str | None = Field(default=None, max_length=4_000)
    research_depth: ResearchDepth | None = None
    format_slug: str | None = Field(default=None, max_length=64)


class BriefActionRunRequest(BriefActionRequest):
    """Run on the server; the open chat is not offered for briefs."""

    target: Literal["integrated"]
    confirm_unknown_cost: bool = False


class BriefWriteRequest(WorkspaceRequest):
    """Write a draft from the brief; `preview` returns the estimate and runs nothing."""

    preview: bool = False
    confirm_unknown_cost: bool = False


@router.get("/ideas/{opportunity_id}/brief")
def get_idea_brief(
    opportunity_id: uuid.UUID,
    workspace_id: uuid.UUID = Query(...),  # noqa: B008
    user: dict[str, Any] = Depends(get_current_user),  # noqa: B008
) -> dict[str, Any]:
    """The latest brief of an approved idea with its versions, for any member."""
    return services.get_brief_for_idea(
        workspace_id=workspace_id, opportunity_id=opportunity_id, user_id=user["user_id"]
    )


@router.post("/briefs/{brief_id}/ai-actions/preview", dependencies=[Depends(require_csrf)])
def preview_brief_ai_action(
    brief_id: uuid.UUID,
    payload: BriefActionRequest,
    user: dict[str, Any] = Depends(get_current_user),  # noqa: B008
) -> dict[str, Any]:
    """Prompt, estimate and budget for a brief action; no search and no LLM call."""
    return services.build_brief_ai_action(
        workspace_id=payload.workspace_id,
        brief_id=brief_id,
        user_id=user["user_id"],
        kind=payload.kind,
        instructions=payload.instructions,
        research_depth=payload.research_depth,
        format_slug=payload.format_slug,
    )


@router.post("/briefs/{brief_id}/ai-actions", dependencies=[Depends(require_csrf)])
def run_brief_ai_action(
    brief_id: uuid.UUID,
    payload: BriefActionRunRequest,
    user: dict[str, Any] = Depends(get_current_user),  # noqa: B008
) -> dict[str, Any]:
    """Run a brief action: it adds a brief version and keeps the old ones."""
    return services.run_brief_ai_action(
        workspace_id=payload.workspace_id,
        brief_id=brief_id,
        user_id=user["user_id"],
        kind=payload.kind,
        target=payload.target,
        instructions=payload.instructions,
        research_depth=payload.research_depth,
        format_slug=payload.format_slug,
        confirm_unknown_cost=payload.confirm_unknown_cost,
        offline=_offline_brief(payload.workspace_id, user["user_id"]),
    )


@router.post("/briefs/{brief_id}/write", dependencies=[Depends(require_csrf)])
def write_brief_draft(
    brief_id: uuid.UUID,
    payload: BriefWriteRequest,
    user: dict[str, Any] = Depends(get_current_user),  # noqa: B008
) -> dict[str, Any]:
    """Write a draft from the latest brief, or preview the cost of doing so."""
    ids = {
        "workspace_id": payload.workspace_id,
        "brief_id": brief_id,
        "user_id": user["user_id"],
    }
    if payload.preview:
        return services.preview_write_draft(**ids)
    return services.write_brief_draft(
        **ids,
        confirm_unknown_cost=payload.confirm_unknown_cost,
        offline=_offline_brief(payload.workspace_id, user["user_id"]),
    )


class PublishOptionsRequest(WorkspaceRequest):
    """Publish option; unset keeps the publisher's default (staging always forces draft)."""

    model_config = ConfigDict(extra="forbid")

    mode: Literal["draft", "live"] | None = None


@router.post("/drafts/{draft_id}/publish", dependencies=[Depends(require_csrf)])
def publish_draft(
    draft_id: uuid.UUID,
    payload: PublishOptionsRequest,
    user: dict[str, Any] = Depends(get_current_user),  # noqa: B008
) -> dict[str, Any]:
    """Publish an approved draft through the configured publisher."""
    return services.publish_draft(
        workspace_id=payload.workspace_id,
        draft_id=draft_id,
        user_id=user["user_id"],
        mode=payload.mode,
    )


class DraftImportRequest(BaseModel):
    """External Markdown draft; `adapt` rewrites it for this workspace's brand first (ADR-034)."""

    workspace_id: uuid.UUID
    body_md: str = Field(min_length=1)  # the service checks the length, after the role
    brief_id: uuid.UUID | None = None
    format: Literal["blog-short", "blog", "blog-long"] = "blog"
    primary_keyword: str | None = Field(default=None, max_length=200)
    deterministic_only: bool = True
    adapt: bool = False

    @model_validator(mode="after")
    def _adapt_starts_its_own_brief(self) -> DraftImportRequest:
        if self.adapt and self.brief_id is not None:
            msg = "An adapted draft gets its own brief: leave brief_id empty"
            raise ValueError(msg)
        return self


@router.post("/drafts/import", status_code=201, dependencies=[Depends(require_csrf)])
def import_draft(
    payload: DraftImportRequest,
    user: dict[str, Any] = Depends(get_current_user),  # noqa: B008
) -> dict[str, Any]:
    """Import a Markdown draft at Gate 2; the server reads no files and never approves it."""
    common: dict[str, Any] = {
        "workspace_id": payload.workspace_id,
        "user_id": user["user_id"],
        "markdown_text": payload.body_md,
        "format_slug": payload.format,
        "primary_keyword": payload.primary_keyword,
        "deterministic_only": payload.deterministic_only,
    }
    if payload.adapt:
        return services.adapt_draft_for_workspace(**common)
    return services.import_external_draft(brief_id=payload.brief_id, **common)
