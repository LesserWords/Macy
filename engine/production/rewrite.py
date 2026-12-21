"""Modular Seovela-style LLM rewrite modes decoupled from quality checks (M6-01 D4, ADR-028)."""

from __future__ import annotations

import hashlib
import uuid
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import psycopg

from engine import llm
from engine.contracts import BrandProfile, ContentDraft, ImageSlot
from engine.integrations.fakes import FakeLLM
from engine.integrations.ports import LLMPort

SUPPORTED_REWRITE_MODES: tuple[str, ...] = (
    "improve",
    "simplify",
    "seo_optimize",
    "adapt_brand",
    "apply_findings",
    "change_request",
)
REWRITE_VERSION_PREFIX = "rewrite_draft.md"
PROMPT_FILE = Path(__file__).resolve().parent.parent.parent / "prompts" / "rewrite_draft.md"


def get_rewrite_prompt_and_version() -> tuple[str, str]:
    """Load prompts/rewrite_draft.md and return (content, deterministic sha256 tag)."""
    body = PROMPT_FILE.read_text(encoding="utf-8")
    digest = hashlib.sha256(body.encode("utf-8")).hexdigest()[:16]
    return body, f"{REWRITE_VERSION_PREFIX}:{digest}"


def build_rewrite_input(  # noqa: PLR0913
    draft: Mapping[str, Any],
    *,
    mode: str,
    primary_keyword: str | None,
    locale: str,
    target_brand: BrandProfile | Mapping[str, Any] | None = None,
    target_industry: Mapping[str, Any] | None = None,
    extra: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """JSON input of the rewrite template; Send to AI shows and sends this one (ADR-047)."""
    required_facts = [
        {"fact": c["text"], "source_id": str(c["source_id"])}
        for c in draft.get("claims") or []
        if c.get("kind") == "fact" and c.get("source_id")
    ]
    payload: dict[str, Any] = {
        "rewrite_mode": mode,
        "locale": locale,
        "draft": dict(draft),
        "brief": {
            "topic": draft["title"],
            "primary_keyword": (primary_keyword or draft["title"]).strip(),
            "required_facts": required_facts,
        },
    }
    if target_brand is not None:
        payload["target_brand"] = (
            target_brand.model_dump(mode="json")
            if isinstance(target_brand, BrandProfile)
            else dict(target_brand)
        )
    if target_industry is not None:
        payload["target_industry"] = dict(target_industry)
    clash = sorted(set(extra or {}) & set(payload))
    if clash:
        msg = f"Extra rewrite input cannot replace {', '.join(clash)}"
        raise ValueError(msg)
    return {**payload, **(extra or {})}


def rewrite_draft(  # noqa: PLR0913
    draft: ContentDraft | Mapping[str, Any],
    *,
    mode: str = "improve",
    primary_keyword: str | None = None,
    locale: str = "pt-BR",
    target_brand: BrandProfile | Mapping[str, Any] | None = None,
    target_industry: Mapping[str, Any] | None = None,
    extra: Mapping[str, Any] | None = None,
    llm_adapter: LLMPort | None = None,
    model: str | None = None,
    workspace_id: uuid.UUID | None = None,
    run_id: uuid.UUID | None = None,
    conn: psycopg.Connection[Any] | None = None,
) -> ContentDraft:
    """Rewrite an existing ContentDraft with an independent LLM mode."""
    norm_mode = mode.strip().lower()
    if norm_mode not in SUPPORTED_REWRITE_MODES:
        msg = f"Unsupported rewrite mode '{mode}'. Supported: {', '.join(SUPPORTED_REWRITE_MODES)}"
        raise ValueError(msg)

    draft_model = draft if isinstance(draft, ContentDraft) else ContentDraft.model_validate(draft)
    prompt, prompt_ver = get_rewrite_prompt_and_version()
    payload = build_rewrite_input(
        draft_model.model_dump(mode="json"),
        mode=norm_mode,
        primary_keyword=primary_keyword,
        locale=locale,
        target_brand=target_brand,
        target_industry=target_industry,
        extra=extra,
    )
    resolved_llm = llm_adapter or (FakeLLM() if conn is None else None)
    rewritten: ContentDraft = llm.structured_call(
        stage="write",
        model_cls=ContentDraft,
        prompt=prompt,
        input=payload,
        workspace_id=workspace_id,
        run_id=run_id,
        conn=conn,
        plugin=llm.metered_adapter(conn, workspace_id, resolved_llm, run_id),
        reasoning_effort="high",
        prompt_version=prompt_ver,
        model=model,
    )
    rewritten.image_slots = _merge_image_slots(draft_model.image_slots, rewritten.image_slots)
    return rewritten


def _merge_image_slots(original: list[ImageSlot], proposed: list[ImageSlot]) -> list[ImageSlot]:
    """Keep the original slots; take only `prompt` and `alt_text` from the model, by slot id.

    A dropped slot stays (a lost marker is flagged by image_anchor), an extra one is ignored,
    and `asset_url` never comes from the model (ADR-048 §6).
    """
    if not original:
        return [slot.model_copy(update={"asset_url": None}) for slot in proposed]
    by_id = {slot.id: slot for slot in proposed}
    return [
        slot.model_copy(
            update={
                "prompt": by_id[slot.id].prompt or slot.prompt,
                "alt_text": by_id[slot.id].alt_text or slot.alt_text,
            }
        )
        if slot.id in by_id
        else slot
        for slot in original
    ]
