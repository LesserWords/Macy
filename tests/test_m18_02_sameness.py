"""M18-02: deterministic batch sameness check (shape and text similarity vs recent drafts)."""

from __future__ import annotations

from engine.contracts import ContentDraft


def _draft(
    *,
    h2s: list[str],
    opening: str,
    closing: str,
    faq: int = 3,
    cta: str = "Ver a demonstracao guiada",
) -> ContentDraft:
    sections = "\n\n".join(f"## {h}\n\nTexto da secao {h}." for h in h2s)
    return ContentDraft(
        title="Titulo",
        meta_description="m",
        slug="s",
        body_md=f"{opening}\n\n{sections}\n\n{closing}",
        faq=[{"question": f"Pergunta {i}?", "answer": "Resposta."} for i in range(faq)],
        cta={"button_text": cta},
    )


BASE_H2 = ["O problema", "Por que acontece", "Como resolver", "Checklist", "Conclusao"]


def test_identical_shape_against_three_of_last_five_is_reported() -> None:
    from engine.quality.sameness import check_sameness

    recent = [
        _draft(
            h2s=[f"Tema {i} {h}" for h in BASE_H2], opening=f"Abertura {i}.", closing=f"Fim {i}."
        )
        for i in range(5)
    ]
    draft = _draft(h2s=["A", "B", "C", "D", "E"], opening="Outra abertura.", closing="Outro fim.")

    report = check_sameness(draft, recent)

    assert [f.criterion for f in report.findings] == ["structure_repeat"]
    finding = report.findings[0]
    assert finding.severity == "major"
    assert finding.responsible_module == "brief"
    assert "5 H2" in finding.detail
    assert report.signals["shape_matches"] == 5


def test_similar_opening_and_headings_are_reported() -> None:
    from engine.quality.sameness import check_sameness

    opening = "Toda otica sabe que o estoque parado corroi a margem no fim do mes."
    recent = [
        _draft(h2s=BASE_H2, opening=opening, closing="Conclusao unica.", faq=1, cta="Outro"),
    ]
    draft = _draft(
        h2s=[*BASE_H2, "Extra"],
        opening=opening.replace("mes", "ano"),
        closing="Um fecho diferente e longo.",
        faq=0,
        cta="Fale conosco",
    )

    report = check_sameness(draft, recent)

    details = " ".join(f.detail for f in report.findings)
    assert len(report.findings) == 1
    assert "opening" in details
    assert "headings" in details


def test_similar_closing_is_reported() -> None:
    from engine.quality.sameness import check_sameness

    closing = "Fale com a equipe e veja o sistema funcionando na sua loja ainda hoje."
    recent = [_draft(h2s=["Um"], opening="Abertura antiga.", closing=closing, faq=1, cta="X")]
    draft = _draft(
        h2s=["Outro"], opening="Texto novo e diferente.", closing=closing, faq=0, cta="Y"
    )

    report = check_sameness(draft, recent)

    assert "closing" in report.findings[0].detail


def test_varied_drafts_pass() -> None:
    from engine.quality.sameness import check_sameness

    recent = [
        _draft(
            h2s=[f"Assunto {i}", f"Detalhe {i}"],
            opening=f"Uma abertura propria numero {i} sobre caixa.",
            closing=f"Encerramento {i} sobre caixa.",
            faq=i % 2,
            cta=f"CTA {i}",
        )
        for i in range(5)
    ]
    draft = _draft(
        h2s=["Mala de condicional", "Controle de saida", "Devolucao", "Indicadores"],
        opening="Quando a cliente leva pecas para provar em casa, o risco e a peca sumir.",
        closing="Com a mala registrada, a loja sabe o que saiu e o que voltou.",
        faq=2,
        cta="Ver como funciona",
    )

    report = check_sameness(draft, recent)

    assert report.findings == []
    assert report.signals["compared"] == 5


def test_no_recent_drafts_means_no_findings() -> None:
    from engine.quality.sameness import check_sameness

    report = check_sameness(_draft(h2s=BASE_H2, opening="a", closing="b"), [])
    assert report.findings == []
    assert report.signals["compared"] == 0


def test_trigram_similarity_bounds() -> None:
    from engine.quality.sameness import trigram_similarity

    assert trigram_similarity("abc abc", "abc abc") == 1.0
    assert trigram_similarity("", "") == 0.0
    assert trigram_similarity("estoque parado", "lente multifocal") < 0.2
