"""M18-06 S8a (#137): image slots in exports, webhook payload and JSON-LD (ADR-048)."""

from __future__ import annotations

import uuid
from pathlib import Path
from typing import Any

from engine.contracts import ContentDraft, ImageSlot, PublishRequest
from engine.integrations.markdown_export import MarkdownExportPublisher
from engine.production.schema import generate_schema

HERO_URL = "https://cdn.example.com/h.webp"
BODY = "# T\n\nIntro.\n\n## A\n\n<!-- macy:image chart -->\n\nEnd.\n"


def _slot(slot_id: str, purpose: str = "inline", **kwargs: Any) -> ImageSlot:
    return ImageSlot(
        id=slot_id, purpose=purpose, prompt=f"Prompt {slot_id}", alt_text=f"Alt {slot_id}", **kwargs
    )


def _request(slots: list[ImageSlot], body: str = BODY) -> PublishRequest:
    draft = ContentDraft(title="T", meta_description="M", slug="t", body_md=body, image_slots=slots)
    schema = generate_schema("Article", draft=draft, locale="pt-BR")
    return PublishRequest(
        draft_id=uuid.uuid4(),
        draft=draft,
        locale="pt-BR",
        destination="blog",
        schema_json_ld=schema,
    )


def _export(tmp_path: Path, request: PublishRequest) -> str:
    publisher = MarkdownExportPublisher(MarkdownExportPublisher.Settings(export_dir=str(tmp_path)))
    publisher.publish(request)
    return (tmp_path / "blog" / "t.md").read_text(encoding="utf-8")


def test_placeholders_then_delivered_hero(tmp_path: Path) -> None:
    slots = [_slot("hero", "hero"), _slot("chart")]
    before = _export(tmp_path / "a", _request(slots))
    assert before.count("<!-- macy:image") == 2
    assert "![" not in before
    assert "Prompt hero" in before
    assert "image:" not in before
    slots[0] = slots[0].model_copy(update={"asset_url": HERO_URL})
    request = _request(slots)
    after = _export(tmp_path / "b", request)
    assert f"![Alt hero]({HERO_URL})" in after
    assert after.count("<!-- macy:image") == 1
    assert "chart" in after
    assert request.schema_json_ld is not None
    assert isinstance(request.schema_json_ld, dict)
    assert request.schema_json_ld["image"] == HERO_URL


def test_json_ld_image_only_from_delivered_hero() -> None:
    inline = _slot("chart", asset_url=HERO_URL)
    undelivered = _slot("hero", "hero")
    for slots in ([inline], [undelivered], []):
        draft = ContentDraft(title="T", meta_description="M", slug="t", body_md=BODY)
        draft.image_slots = slots
        assert "image" not in generate_schema("Article", draft=draft)


def test_export_neutralises_injection(tmp_path: Path) -> None:
    slot = _slot(
        "chart",
        asset_url="https://cdn.example.com/a (1).webp",
    ).model_copy(update={"prompt": "--><script>x</script>", "alt_text": "a [b](javascript:x)\nc"})
    placeholder = _slot("other").model_copy(update={"prompt": "x --> <script>y</script> -- z"})
    body = "# T\n\n<!-- macy:image chart -->\n\n<!-- macy:image other -->\n"
    out = _export(tmp_path, _request([slot, placeholder], body))
    assert "<script>" not in out
    assert "a [b]" not in out
    assert "![a \\[b\\](javascript:x) c](" in out
    assert "(https://cdn.example.com/a%20%281%29.webp)" in out
    for line in out.splitlines():
        if line.startswith("<!-- macy:image"):
            assert line.endswith("-->")
            assert line.count("-->") == 1
            assert "--" not in line.removeprefix("<!--").removesuffix("-->")


def test_webhook_payload_has_image_slots() -> None:
    request = _request([_slot("hero", "hero", asset_url=HERO_URL)])
    dumped = request.model_dump(mode="json")
    assert dumped["draft"]["image_slots"][0]["asset_url"] == HERO_URL


def test_marker_only_for_inline_and_diagram(tmp_path: Path) -> None:
    slots = [_slot("hero", "hero"), _slot("share", "social"), _slot("chart")]
    markers = "\n\n".join(f"<!-- macy:image {i} -->" for i in ("hero", "share", "chart"))
    body = f"# T\n\n{markers}\n"
    out = _export(tmp_path, _request(slots, body))
    assert out.count("Prompt hero") == 1
    assert "Prompt share" not in out
    assert "Prompt chart" in out


def test_duplicate_slot_id_keeps_first(tmp_path: Path) -> None:
    first, second = _slot("chart"), _slot("chart").model_copy(update={"prompt": "Second"})
    out = _export(tmp_path, _request([first, second]))
    assert "Prompt chart" in out
    assert "Second" not in out
