"""Deterministic batch sameness check against a workspace's recent drafts (M18-02, F14)."""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any

from engine.contracts import ContentDraft, Finding

RECENT_LIMIT = 10
SHAPE_WINDOW = 5
SHAPE_MIN_MATCHES = 3
OPENING_THRESHOLD = 0.6
HEADINGS_THRESHOLD = 0.5
CLOSING_THRESHOLD = 0.6

_H2_RE = re.compile(r"^##\s+(.+?)\s*$", re.MULTILINE)
_SPACE_RE = re.compile(r"\s+")


@dataclass(frozen=True)
class SamenessReport:
    """Findings plus the raw signals shown to the reviewer and at Gate 2."""

    findings: list[Finding] = field(default_factory=list)
    signals: dict[str, Any] = field(default_factory=dict)


def _norm(text: str) -> str:
    return _SPACE_RE.sub(" ", text.casefold()).strip()


def _grams(text: str) -> set[str]:
    norm = _norm(text)
    return {norm[i : i + 3] for i in range(len(norm) - 2)}


def trigram_similarity(a: str, b: str) -> float:
    """Jaccard similarity of character trigrams (0.0 when either text is empty)."""
    grams_a, grams_b = _grams(a), _grams(b)
    if not grams_a or not grams_b:
        return 0.0
    return len(grams_a & grams_b) / len(grams_a | grams_b)


def _paragraphs(body_md: str) -> list[str]:
    return [p.strip() for p in re.split(r"\n\s*\n", body_md) if p.strip()]


def _shape(draft: ContentDraft) -> dict[str, Any]:
    paras = [p for p in _paragraphs(draft.body_md) if not p.startswith("#")]
    return {
        "h2": len(_H2_RE.findall(draft.body_md)),
        "faq": len(draft.faq),
        "cta": _norm(draft.cta.button_text),
        "headings": {_norm(h) for h in _H2_RE.findall(draft.body_md)},
        "opening": paras[0] if paras else "",
        "closing": paras[-1] if paras else "",
    }


def _jaccard(a: set[str], b: set[str]) -> float:
    return len(a & b) / len(a | b) if a and b else 0.0


def _text_reasons(cur: dict[str, Any], others: list[dict[str, Any]]) -> list[str]:
    def best(score: Any) -> float:
        return max((score(o) for o in others), default=0.0)

    opening = best(lambda o: trigram_similarity(cur["opening"], o["opening"]))
    headings = best(lambda o: _jaccard(cur["headings"], o["headings"]))
    closing = best(lambda o: trigram_similarity(cur["closing"], o["closing"]))
    reasons = []
    if opening > OPENING_THRESHOLD:
        reasons.append(f"opening is {opening:.0%} similar to a recent draft")
    if headings > HEADINGS_THRESHOLD:
        reasons.append(f"headings overlap {headings:.0%} with a recent draft")
    if closing > CLOSING_THRESHOLD:
        reasons.append(f"closing is {closing:.0%} similar to a recent draft")
    return reasons


def check_sameness(draft: ContentDraft, recent: Sequence[ContentDraft]) -> SamenessReport:
    """Compare `draft` with the workspace's most recent drafts (newest first)."""
    cur = _shape(draft)
    others = [_shape(d) for d in recent[:RECENT_LIMIT]]
    shape_key = (cur["h2"], cur["faq"], cur["cta"])
    shape_matches = sum(
        1 for o in others[:SHAPE_WINDOW] if (o["h2"], o["faq"], o["cta"]) == shape_key
    )
    reasons = []
    if shape_matches >= SHAPE_MIN_MATCHES:
        reasons.append(
            f"same shape ({cur['h2']} H2, {cur['faq']} FAQ, same CTA) as "
            f"{shape_matches} of the last {min(len(others), SHAPE_WINDOW)} drafts"
        )
    reasons += _text_reasons(cur, others)
    findings = (
        [
            Finding(
                criterion="structure_repeat",
                severity="major",
                detail="; ".join(reasons) + ". Vary structure, angle and format in the brief.",
                responsible_module="brief",
            )
        ]
        if reasons
        else []
    )
    signals = {"compared": len(others), "shape_matches": shape_matches, "reasons": reasons}
    return SamenessReport(findings=findings, signals=signals)
