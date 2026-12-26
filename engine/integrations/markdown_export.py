"""Markdown export publisher plugin implementing PublisherPort (F16 AC6, ADR-021)."""

from __future__ import annotations

import re
import urllib.parse
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, ConfigDict

from engine.contracts import (
    DraftCTA,
    ImageSlot,
    PublishDefaultMode,
    PublishedContent,
    PublishError,
    PublishRequest,
)
from engine.safe_http import without_credentials

_SEGMENT_RE = re.compile(r"[^a-zA-Z0-9_-]+")
_MARKER_RE = re.compile(r"<!-- macy:image ([^ >]+) -->")
_SLOT_ID_RE = re.compile(r"^[a-z0-9-]{1,32}$")
_ALT_ESCAPE_RE = re.compile(r"([\\\[\]])")


def _sanitize_segment(value: str, fallback: str) -> str:
    cleaned = _SEGMENT_RE.sub("-", value).strip("-_")
    return cleaned or fallback


def _format_cta_section(cta: DraftCTA | dict[str, str]) -> str:
    if not cta:
        return ""
    headline = str(cta.get("headline") or "").strip()
    body = str(cta.get("body") or cta.get("text") or "").strip()
    button = str(cta.get("button_text") or "").strip()
    core = " — ".join(part for part in (headline, body) if part)
    if button and core:
        return f"{core} ({button})"
    if button:
        return button
    return core


def _image_markdown(slot: ImageSlot) -> str:
    """Delivered image, or a placeholder comment that cannot close early (ADR-048)."""
    if slot.asset_url:
        alt = _ALT_ESCAPE_RE.sub(r"\\\1", " ".join(slot.alt_text.split()))
        url = urllib.parse.quote(slot.asset_url, safe=":/?#@!$&*+,;=%~")
        return f"![{alt}]({url})"
    inner = f"macy:image {slot.id} {slot.purpose}: {slot.prompt}"
    inner = re.sub(r"-{2,}", "-", inner).replace("<", "&lt;").replace(">", "&gt;")
    return f"<!-- {' '.join(inner.split())} -->"


def _body_with_images(body_md: str, slots: list[ImageSlot]) -> str:
    """Put each slot at its marker (hero at the top, social nowhere); drop unknown markers."""
    valid: dict[str, ImageSlot] = {}
    for s in slots:
        if _SLOT_ID_RE.fullmatch(s.id):
            valid.setdefault(s.id, s)  # the first slot of a duplicate id, as the SQL update does
    marked = {i: s for i, s in valid.items() if s.purpose in ("inline", "diagram")}
    body = _MARKER_RE.sub(
        lambda m: _image_markdown(marked[m[1]]) if m[1] in marked else "", body_md.strip()
    )
    heroes = [_image_markdown(s) for s in valid.values() if s.purpose == "hero"]
    return "\n\n".join([*heroes, body])


def _render_markdown(request: PublishRequest) -> str:
    frontmatter: dict[str, Any] = {
        "title": request.draft.title,
        "meta_description": request.draft.meta_description,
        "slug": request.draft.slug,
        "locale": request.locale,
        "destination": request.destination,
        "mode": request.mode,
        "draft": request.mode != "live",
        "draft_id": str(request.draft_id),
    }
    if request.scheduled_at is not None:
        frontmatter["scheduled_at"] = request.scheduled_at.isoformat()
    if request.schema_json_ld is not None:
        frontmatter["schema_json_ld"] = request.schema_json_ld

    fm_yaml = yaml.safe_dump(
        frontmatter,
        sort_keys=False,
        allow_unicode=True,
        default_flow_style=False,
    ).strip()

    body = _body_with_images(request.draft.body_md, request.draft.image_slots)
    parts = [f"---\n{fm_yaml}\n---", body]
    if request.draft.faq:
        faq_lines = ["## FAQ", ""]
        for item in request.draft.faq:
            q_txt = str(item.get("question") or item.get("q") or "").strip()
            a_txt = str(item.get("answer") or item.get("a") or "").strip()
            faq_lines.append(f"- **{q_txt}** — {a_txt}")
        parts.append("\n".join(faq_lines))

    cta_text = _format_cta_section(request.draft.cta)
    if cta_text:
        parts.append(f"## CTA\n\n{cta_text}")

    return "\n\n".join(parts).rstrip() + "\n"


class MarkdownExportPublisher:
    """Writes approved drafts to local Markdown files with YAML front-matter."""

    SUPPORTED_LOCALES: tuple[str, ...] = ("pt-BR", "en-US")

    class Settings(BaseModel):
        model_config = ConfigDict(extra="forbid")
        export_dir: str = "./exports"
        base_url: str | None = None
        default_mode: PublishDefaultMode = "draft"

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or self.Settings()
        self._exported: dict[tuple[uuid.UUID, str], PublishedContent] = {}

    def healthcheck(self) -> None:
        """Verify that export_dir is non-empty and writable."""
        raw_dir = self.settings.export_dir.strip()
        if not raw_dir:
            msg = "markdown_export export_dir cannot be empty"
            raise ValueError(msg)
        root = Path(raw_dir)
        if root.exists() and not root.is_dir():
            msg = f"export_dir '{root}' exists and is not a directory"
            raise ValueError(msg)
        root.mkdir(parents=True, exist_ok=True)

    def publish(self, request: PublishRequest) -> PublishedContent:
        """Export draft Markdown file idempotently and return PublishedContent."""
        self.healthcheck()
        base_url = without_credentials(self.settings.base_url or "", keep_query=False)
        if base_url == "hidden address":
            msg = (
                "The base_url of the export app has a malformed host or port, or an '@' that can "
                "follow a password. An admin must save the app again with a corrected address."
            )
            raise PublishError(msg)
        key = (request.draft_id, request.destination)
        cached = self._exported.get(key)
        if cached is not None:
            return cached

        root_dir = Path(self.settings.export_dir.strip()).resolve()
        safe_dest = _sanitize_segment(request.destination, "default")
        safe_slug = _sanitize_segment(request.draft.slug, str(request.draft_id))
        dest_dir = (root_dir / safe_dest).resolve()
        dest_dir.mkdir(parents=True, exist_ok=True)

        target_file = (dest_dir / f"{safe_slug}.md").resolve()
        if not target_file.is_relative_to(root_dir):  # pragma: no cover
            msg = f"Resolved export path '{target_file}' escapes export_dir"
            raise ValueError(msg)

        markdown = _render_markdown(request)
        target_file.write_text(markdown, encoding="utf-8")

        pub_at = datetime.fromtimestamp(target_file.stat().st_mtime, tz=UTC)
        url = f"{base_url.rstrip('/')}/{safe_slug}" if base_url else target_file.as_uri()
        result = PublishedContent(
            destination=request.destination,
            external_id=f"md-{request.draft_id}",
            url=url,
            published_at=pub_at,
            raw={
                "path": str(target_file),
                "mode": request.mode,
                "is_live": request.mode == "live",
                "draft": request.mode != "live",
            },
        )
        self._exported[key] = result
        return result
