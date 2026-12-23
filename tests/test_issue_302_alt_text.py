"""The prohibited phrases check reads image alt text, not image prompts (issue #302)."""

from __future__ import annotations

from engine.contracts import ContentDraft, ImageSlot
from engine.quality.checks import check_no_prohibited_phrases


def _draft(*, prompt: str, alt_text: str) -> ContentDraft:
    return ContentDraft(
        title="Estoque em oticas",
        meta_description="Como girar o estoque de armacoes.",
        slug="estoque-em-oticas",
        body_md="# Estoque\n\nTexto limpo sobre giro de estoque.",
        image_slots=[ImageSlot(id="hero", purpose="hero", prompt=prompt, alt_text=alt_text)],
    )


def test_a_banned_phrase_in_alt_text_fails_the_check() -> None:
    draft = _draft(prompt="Loja de oticas", alt_text="Banner: guaranteed win today")

    result = check_no_prohibited_phrases(draft, ["guaranteed win"])

    assert result.passed is False
    assert "image_alt:hero" in result.detail


def test_an_image_prompt_is_not_checked() -> None:
    draft = _draft(prompt="Poster that says guaranteed win", alt_text="Loja de oticas")

    result = check_no_prohibited_phrases(draft, ["guaranteed win"])

    assert result.passed is True
