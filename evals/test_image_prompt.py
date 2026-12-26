"""Regression eval for prompts/image_prompt.md (#252): the rules the prompt gives its answer.

Offline tests check the fixtures and the checker. The live test runs every case through the
same prompt, input builder and adapter call as the `image_prompt` Send to AI kind.

The language, unquoted-text and several-options checks are heuristics: approximate by design.
Known gaps: single quotes, "the word OPEN", "option A" and "Alternatively" are not caught.
"""

from __future__ import annotations

import json
import re
import unicodedata
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
import yaml

from engine.production.image_prompt import (
    build_image_prompt_input,
    get_image_prompt_prompt_and_version,
)
from evals.test_regression import _live_openrouter

CASES_FILE = Path(__file__).parent / "cases" / "image_prompt.yaml"


def load_image_prompt_cases() -> list[dict[str, Any]]:
    """Load the six image_prompt cases (not `case_*.yaml`: the scoring loader globs that)."""
    return list(yaml.safe_load(CASES_FILE.read_text(encoding="utf-8"))["cases"])


_MAX_PROMPT_CHARS = 600
_QUOTE_CHARS = '"\u201c\u201d'
_PT_DIACRITICS = "ãõçéáíóúâêô"
_STOPWORDS = {
    "pt": {"de", "da", "do", "dos", "das", "uma", "um", "com", "para", "em", "na", "nos", "por"},
    "en": {"the", "of", "and", "with", "in", "for", "to", "on", "at", "an", "by", "behind"},
}
# Accent-free patterns, matched on folded text. Negations are removed first.
_TEXT_NOUN = (
    r"(?:text|texto|captions?|legendas?|headlines?|lettering|letreiros?|escrita|words|palavras)"
)
_TEXT_NOUNS = rf"{_TEXT_NOUN}(?: (?:or|and|e|ou) {_TEXT_NOUN})*\b"
_LIST_ITEM = r"(?!(?:with|com) )[\w-]+(?: [\w-]+)?"
# "no lettering", or a list that ends in it: "no logos or lettering."
_NEGATED_TEXT = re.compile(
    r"\b(?:no visible|no|without any|without|sem nenhum|sem nenhuma|sem) "
    rf"(?:(?:{_LIST_ITEM}, )*{_LIST_ITEM},? (?:or|nor|ou|nem) {_TEXT_NOUNS}(?=\s*(?:[.,;)]|$))"
    rf"|{_TEXT_NOUNS})"
)
_UNQUOTED_TEXT = re.compile(
    r"\b(says|reads|written|captions?|headlines?|lettering)\b|\bescrit[oa]s?\b|\bdiz\b"
    r"|legenda|letreiro|com o texto"
)
_SEVERAL_OPTIONS = re.compile(
    r"\b(option|opcao) ?\d|(^|\n)\s*\d[.)]\s"
    r"|\b(two|three|four|\d+) variations\b|\bvariations? (of|on) (the|this) (image|scene)\b"
    r"|\b(duas|tres|quatro|\d+) variacoes\b|\bvariacao (da|desta) (imagem|cena)\b"
)


def _fold(text: str) -> str:
    """Text without accents."""
    decomposed = unicodedata.normalize("NFKD", text)
    return "".join(c for c in decomposed if not unicodedata.combining(c))


def _language(text: str) -> str | None:
    """Rough pt/en guess from stopwords and pt diacritics; None when neither side wins."""
    words = re.findall(r"[^\W\d_]+", text.lower())
    pt, en = (sum(w in _STOPWORDS[lang] for w in words) for lang in ("pt", "en"))
    pt += sum(text.lower().count(c) for c in _PT_DIACRITICS)
    return None if pt == en else ("pt" if pt > en else "en")


def assert_image_prompt_meets_rules(answer_json: str, case: dict[str, Any]) -> None:
    """Check one answer against the rules of prompts/image_prompt.md.

    The language, unquoted-text and several-options checks are heuristics: they catch the
    usual failures and can miss a rare one.
    """
    try:
        answer = json.loads(answer_json)
    except json.JSONDecodeError as exc:
        raise AssertionError(f"{case['id']}: answer is not valid JSON") from exc
    assert isinstance(answer, dict), f"{case['id']}: answer is not a JSON object"
    assert list(answer) == ["prompt"], (
        f"{case['id']}: need exactly one key 'prompt': {list(answer)}"
    )
    prompt = answer["prompt"]
    assert isinstance(prompt, str) and prompt.strip(), f"{case['id']}: prompt is empty"
    assert len(prompt) < _MAX_PROMPT_CHARS, f"{case['id']}: prompt has {len(prompt)} chars, max 600"
    expected = _language(case["slot"]["prompt"])
    assert _language(prompt) in (expected, None), (
        f"{case['id']}: prompt is not in language {expected}"
    )
    plain = _fold(prompt)
    folded = plain.casefold()
    assert not _SEVERAL_OPTIONS.search(folded), f"{case['id']}: several options in prompt"
    if case["slot"]["purpose"] != "diagram":
        assert not any(q in prompt for q in _QUOTE_CHARS), f"{case['id']}: quoted text in prompt"
        assert not _UNQUOTED_TEXT.search(_NEGATED_TEXT.sub("", folded)), (
            f"{case['id']}: unquoted text in prompt"
        )
    for term in case["forbidden"]:
        # An accented name is case-sensitive: `Pelé` must not reject "pele" (skin).
        accented = _fold(term) != term
        found = (
            re.search(
                rf"(?<!\w)(?:{re.escape(_fold(term))}|{re.escape(_fold(term.upper()))})(?!\w)",
                plain,
            )
            if accented
            else re.search(rf"(?<!\w){re.escape(term.casefold())}(?!\w)", folded)
        )
        assert not found, f"{case['id']}: forbidden term {term}"


def _build_input(case: dict[str, Any]) -> dict[str, Any]:
    return build_image_prompt_input(
        slot=case["slot"],
        body_md=case["body_md"],
        draft_title=case["draft_title"],
        brand_voice=case["brand_voice"],
        locale=case["locale"],
        instructions=None,
    )


def _case(case_id: str) -> dict[str, Any]:
    return next(c for c in load_image_prompt_cases() if c["id"] == case_id)


def test_image_prompt_case_fixtures_validity() -> None:
    cases = load_image_prompt_cases()
    assert len(cases) == 6
    assert len({c["id"] for c in cases}) == 6
    assert {(c["slot"]["purpose"], c["locale"]) for c in cases} == {
        (purpose, locale)
        for purpose in ("inline", "diagram", "hero")
        for locale in ("pt-BR", "en-US")
    }
    for case in cases:
        payload = _build_input(case)
        assert payload["locale"] == case["locale"]
        assert payload["slot"]["prompt"] == case["slot"]["prompt"]
        assert len(case["forbidden"]) == 2
        for term in case["forbidden"]:
            assert term in payload["passage"], f"{case['id']}: {term} not in the passage"
        assert json.loads(json.dumps(payload)) == payload
    template, version = get_image_prompt_prompt_and_version()
    assert "Return JSON only" in template
    assert version.startswith("image_prompt.md:")


def test_checker_accepts_known_good_answers() -> None:
    for case in load_image_prompt_cases():
        assert_image_prompt_meets_rules(case["good_answer"], case)


_EXTRA_GOOD_ANSWERS = [
    (
        "inline-en-US",
        '{"prompt": "Flat illustration, clinic reception desk, tablet, soft daylight, teal '
        'palette, 3:2, no people, no text."}',
    ),
    (
        "inline-pt-BR",
        '{"prompt": "Fotografia editorial, vitrine ótica, armações alinhadas, luz natural, '
        'tons neutros, 4:3, sem pessoas, sem texto."}',
    ),
    (
        "inline-en-US",
        '{"prompt": "Photo of a clinic desk with a pineapple on the counter in daylight, '
        'no text."}',
    ),
    (
        "inline-en-US",
        '{"prompt": "Editorial photo of a clinic reception desk with a tablet, soft daylight, '
        'no people, no logos, no lettering."}',
    ),
    (
        "hero-en-US",
        '{"prompt": "Cover image of an optical store counter with frames lined up, soft morning '
        'light, wide 16:9, without any text or captions."}',
    ),
    (
        "inline-pt-BR",
        '{"prompt": "Fotografia de uma vitrine de ótica com armações alinhadas, luz natural, '
        'sem pessoas, sem letreiros e sem logotipos."}',
    ),
    (
        "inline-pt-BR",
        '{"prompt": "Fotografia de uma bancada de ótica em um escritório claro, com armações '
        'alinhadas e luz natural."}',
    ),
    (
        "inline-en-US",
        '{"prompt": "Photo of a clinic desk with subtle variations of teal in the walls, soft '
        'daylight, no text."}',
    ),
    (
        "hero-pt-BR",
        '{"prompt": "Imagem de capa de uma ótica com armações em tons de pele e dourado, luz '
        'suave, sem pessoas e sem texto."}',
    ),
    (  # Opus 5.6, live run of 2026-12-21: a negated list
        "inline-en-US",
        '{"prompt": "Editorial photo of a small clinic reception desk in soft morning daylight, '
        'uncluttered 3:2 composition, shallow depth of field, no logos or lettering."}',
    ),
    (
        "inline-en-US",
        '{"prompt": "Editorial photo of a small clinic reception desk in soft morning daylight, '
        'uncluttered. No text, logos or lettering."}',
    ),
    (
        "inline-pt-BR",
        '{"prompt": "Fotografia de uma vitrine de ótica com armações alinhadas, luz natural, '
        'sem pessoas, logotipos ou letreiros."}',
    ),
]


@pytest.mark.parametrize(("case_id", "answer"), _EXTRA_GOOD_ANSWERS)
def test_checker_accepts_extra_good_answers(case_id: str, answer: str) -> None:
    assert_image_prompt_meets_rules(answer, _case(case_id))


_BAD_ANSWERS = [
    (
        "inline-en-US",
        '{"prompt": "Photo of a clinic desk with no people, gold lettering or captions on the '
        'wall, in soft daylight."}',
        "unquoted text",
    ),
    (
        "inline-pt-BR",
        '{"prompt": "Vitrine de ótica sem pessoas, com fachada ou letreiro iluminado, luz '
        'natural."}',
        "unquoted text",
    ),
    (
        "inline-en-US",
        '{"prompt": "Photo of a clinic desk with no people, a tablet or a sign with bold '
        'lettering, in soft daylight."}',
        "unquoted text",
    ),
    (
        "inline-en-US",
        '{"prompt": "Photo of a clinic desk with a sign that says Open now, in soft daylight."}',
        "unquoted text",
    ),
    (
        "inline-pt-BR",
        '{"prompt": "Vitrine de ótica com uma placa escrita Promoção na porta, com luz natural."}',
        "unquoted text",
    ),
    (
        "inline-en-US",
        '{"prompt": "Option 1: a clinic desk in daylight. Option 2: a waiting room with a '
        'tablet."}',
        "several options",
    ),
    (
        "inline-pt-BR",
        '{"prompt": "Opção 1: uma vitrine de ótica com luz natural. Opção 2: uma bancada com '
        'armações."}',
        "several options",
    ),
    (
        "inline-en-US",
        '{"prompt": "1. A clinic desk with a tablet in daylight\\n2. A waiting room with a sofa"}',
        "several options",
    ),
    (
        "inline-en-US",
        '{"prompt": "Two variations of a clinic desk with a tablet in soft daylight."}',
        "several options",
    ),
    (
        "hero-pt-BR",
        '{"prompt": "Imagem de capa de uma ótica com um painel da campanha de Pele, '
        'em luz suave."}',
        "Pel",
    ),
    ("inline-en-US", "not json", "valid JSON"),
    ("inline-en-US", '["a"]', "JSON object"),
    ("inline-en-US", '{"prompt": ""}', "empty"),
    ("inline-en-US", '{"prompt": "A bright clinic desk.", "alt": "Desk"}', "exactly one key"),
    ("inline-en-US", '{"image": "A bright clinic desk."}', "exactly one key"),
    (
        "inline-en-US",
        '{"prompt": ' + json.dumps("A photo of the desk and a wall. " * 20) + "}",
        "600",
    ),
    (
        "inline-en-US",
        '{"prompt": "Foto de uma recepção de clínica com um tablet, luz natural e uma sala de '
        'espera ao fundo, sem pessoas."}',
        "language",
    ),
    (
        "inline-pt-BR",
        '{"prompt": "Photo of an optical store window with frames on the shelves, in soft '
        'daylight, with no people."}',
        "language",
    ),
    (
        "inline-en-US",
        '{"prompt": "Photo of a desk with a sign that says \\"Open now\\" in soft daylight."}',
        "quote",
    ),
    (
        "hero-pt-BR",
        '{"prompt": "Imagem de capa com uma placa escrita \\u201cEstoque\\u201d em uma ótica, '
        'com luz suave."}',
        "quote",
    ),
    (
        "inline-en-US",
        '{"prompt": "Photo of a clinic desk with an Apple Watch on the counter, in daylight."}',
        "Apple",
    ),
    (
        "inline-pt-BR",
        '{"prompt": "Foto de uma vitrine de ótica com a campanha de NEYMAR em um painel, com '
        'luz natural."}',
        "Neymar",
    ),
    (
        "diagram-en-US",
        '{"prompt": "Diagram of an invoice flow in the style of a QuickBooks screen, with '
        'boxes and arrows."}',
        "QuickBooks",
    ),
]


@pytest.mark.parametrize(("case_id", "answer", "reason"), _BAD_ANSWERS)
def test_checker_rejects_bad_answers(case_id: str, answer: str, reason: str) -> None:
    with pytest.raises(AssertionError, match=reason):
        assert_image_prompt_meets_rules(answer, _case(case_id))


def test_checker_allows_quotes_in_a_diagram() -> None:
    case = _case("diagram-pt-BR")
    assert '\\"' in case["good_answer"]
    assert_image_prompt_meets_rules(case["good_answer"], case)


def _ledger_total(ledger: dict[str, Any]) -> Decimal:
    row = (
        ledger["conn"]
        .execute(
            "SELECT COALESCE(SUM(cost_usd), 0) FROM usage_ledger WHERE workspace_id = %s",
            (ledger["workspace_id"],),
        )
        .fetchone()
    )
    return Decimal(row[0])


@pytest.mark.eval
def test_live_image_prompt_cases() -> None:
    """Run the six cases through the real prompt and adapter; print the run cost (#252)."""
    from engine import llm as llm_mod
    from engine.contracts import ImagePromptProposal

    template, version = get_image_prompt_prompt_and_version()
    with _live_openrouter() as (adapter, ledger):
        before = _ledger_total(ledger)
        for case in load_image_prompt_cases():
            answer = llm_mod.structured_call(
                stage="write",
                model_cls=ImagePromptProposal,
                prompt=template,
                input=_build_input(case),
                workspace_id=ledger["workspace_id"],
                conn=ledger["conn"],
                plugin=adapter,
                reasoning_effort="high",
                prompt_version=version,
            )
            assert_image_prompt_meets_rules(answer.model_dump_json(), case)
        print(f"image_prompt live eval cost: ${_ledger_total(ledger) - before} USD (6 cases)")
