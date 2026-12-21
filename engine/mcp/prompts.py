"""Tenant-scoped MCP prompts for structured Gate 2 editorial review."""

from __future__ import annotations

import json
from typing import Any

from engine.mcp.auth import (
    AiActionPromptRequest,
    MCPBundleProtocol,
    raise_sdk_mcp_error,
    resolve_draft_bundle_access,
)


def _format_review_prompt(review: dict[str, Any]) -> str:
    draft = review["draft"]
    ws_id = draft["workspace_id"]
    draft_id = draft["id"]
    payload = draft.get("payload") or {}
    report = review.get("quality_report") or {}
    claims = review.get("claims") or []
    return "\n".join(
        [
            f"# Editorial Review — Draft {draft_id}",
            f"- Title: {payload.get('title') or 'Untitled'}",
            f"- Status: {draft.get('status')} (revision {draft.get('revision')})",
            f"- Evaluation: verdict={report.get('verdict')} score={report.get('score')}",
            f"- Persisted Claims: {len(claims)}",
            f"- Brand Resource: macy://workspaces/{ws_id}/brand",
            f"- Claims Resource: macy://drafts/{draft_id}/claims",
            f"- Weekly Report: macy://workspaces/{ws_id}/weekly-report",
            "",
            "Review brand voice alignment, numeric claim grounding, and rubric findings, "
            "then call `macy_decide_draft` with decision `'approved'` or `'declined'`.",
        ]
    )


def _json_arg(raw: str, name: str, expected: type) -> Any:
    """Prompt arguments are strings; list and object arguments arrive as JSON text."""
    if not raw.strip():
        return None
    try:
        value = json.loads(raw)
    except ValueError as exc:
        msg = f"{name} must be JSON"
        raise ValueError(msg) from exc
    if not isinstance(value, expected):
        msg = f"{name} must be a JSON {expected.__name__}"
        raise ValueError(msg)  # noqa: TRY004
    return value


def register_prompts(bundle: MCPBundleProtocol) -> None:
    """Register tenant-scoped Gate 2 editorial review prompt template."""

    def macy_editorial_review(workspace_id: str, draft_id: str) -> str:
        """Render a structured editorial review checklist for a workspace draft."""
        try:
            ws_uuid, draft_uuid, actor = resolve_draft_bundle_access(
                bundle, draft_id=draft_id, expected_workspace_id=workspace_id
            )
            review = bundle.store.get_draft_review_bundle(
                workspace_id=ws_uuid, draft_id=draft_uuid, user_id=actor.user_id
            )
        except Exception as exc:
            raise_sdk_mcp_error(
                exc, mcp_tool="prompt:macy_editorial_review", workspace_id=workspace_id
            )
        return _format_review_prompt(review)

    def macy_ai_action(  # noqa: PLR0913
        workspace_id: str,
        draft_id: str,
        kind: str,
        instructions: str = "",
        passage: str = "",
        findings: str = "",
        slot_id: str = "",
    ) -> str:
        """Render the Send to AI prompt of a draft action; answer with macy_propose_draft_edit.

        `passage` is a JSON object {text, occurrence}; `findings` a JSON list of
        {source: "quality" | "review", index}; `slot_id` names the slot of `image_prompt`.
        """
        try:
            ws_uuid, draft_uuid, actor = resolve_draft_bundle_access(
                bundle, draft_id=draft_id, expected_workspace_id=workspace_id
            )
            action = bundle.store.ai_action_prompt(
                AiActionPromptRequest(
                    workspace_id=ws_uuid,
                    draft_id=draft_uuid,
                    user_id=actor.user_id,
                    kind=kind,
                    instructions=instructions or None,
                    passage=_json_arg(passage, "passage", dict),
                    findings=tuple(_json_arg(findings, "findings", list) or ()),
                    slot_id=slot_id or None,
                )
            )
        except Exception as exc:
            raise_sdk_mcp_error(exc, mcp_tool="prompt:macy_ai_action", workspace_id=workspace_id)
        answer = (
            f"kind=image_prompt, slot_id={slot_id} and the new prompt as body_md"
            if kind == "image_prompt"
            else "the result as body_md (add title and meta_description when you changed them)"
        )
        return (
            f"{action['prompt_text']}\n\n---\n"
            "When you have the new text, call the MCP tool `macy_propose_draft_edit` with "
            f"workspace_id={ws_uuid}, draft_id={draft_uuid}, "
            f"base_revision={action['base_revision']}, "
            f"base_body_sha256={action['base_body_sha256']}, {answer}. Macy stores a proposal; "
            "an editor accepts it in Draft Studio. It never edits the draft by itself."
        )

    bundle.mcp.prompt()(macy_editorial_review)
    bundle.mcp.prompt()(macy_ai_action)
