"""Send to AI `image_prompt`: input and prompt for one image slot (M18-06 S8c, ADR-048)."""

from __future__ import annotations

import hashlib
from collections.abc import Mapping
from pathlib import Path
from typing import Any

PROMPT_FILE = Path(__file__).resolve().parent.parent.parent / "prompts" / "image_prompt.md"
IMAGE_PROMPT_VERSION_PREFIX = "image_prompt.md"
_MARKED_PURPOSES = ("inline", "diagram")


def get_image_prompt_prompt_and_version() -> tuple[str, str]:
    """Load prompts/image_prompt.md and return (content, deterministic sha256 tag)."""
    body = PROMPT_FILE.read_text(encoding="utf-8")
    digest = hashlib.sha256(body.encode("utf-8")).hexdigest()[:16]
    return body, f"{IMAGE_PROMPT_VERSION_PREFIX}:{digest}"


def slot_passage(slot: Mapping[str, Any], body_md: str) -> str:
    """The blocks just before and after the slot marker; the whole body when it has none."""
    blocks = body_md.split("\n\n")
    marker = f"<!-- macy:image {slot['id']} -->"
    if slot.get("purpose") not in _MARKED_PURPOSES or marker not in blocks:
        return body_md
    at = blocks.index(marker)
    near = [blocks[i] for i in (at - 1, at + 1) if 0 <= i < len(blocks)]
    passage = "\n\n".join(b for b in near if not b.startswith("<!-- macy:image "))
    return passage or body_md  # two markers in a row: no text of its own


def build_image_prompt_input(  # noqa: PLR0913
    *,
    slot: Mapping[str, Any],
    body_md: str,
    draft_title: str,
    brand_voice: Any,
    locale: str,
    instructions: str | None,
) -> dict[str, Any]:
    """JSON input of the image prompt template; Send to AI shows and sends this one."""
    payload: dict[str, Any] = {
        "locale": locale,
        "slot": {
            "id": slot["id"],
            "purpose": slot.get("purpose"),
            "prompt": slot.get("prompt", ""),
            "alt_text": slot.get("alt_text", ""),
            "aspect_ratio": slot.get("aspect_ratio", "16:9"),
            "style_notes": slot.get("style_notes", ""),
        },
        "draft_title": draft_title,
        "passage": slot_passage(slot, body_md),
        "brand_voice": brand_voice,
    }
    if instructions:
        payload["instructions"] = instructions
    return payload
