"""Deterministic batch sameness check against a workspace's recent drafts (M18-02, F14)."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any

from engine.contracts import ContentDraft, Finding


@dataclass(frozen=True)
class SamenessReport:
    """Findings plus the raw signals shown to the reviewer and at Gate 2."""

    findings: list[Finding] = field(default_factory=list)
    signals: dict[str, Any] = field(default_factory=dict)


def trigram_similarity(a: str, b: str) -> float:
    """Jaccard similarity of character trigrams (0.0 when either text is empty)."""
    raise NotImplementedError


def check_sameness(draft: ContentDraft, recent: Sequence[ContentDraft]) -> SamenessReport:
    """Compare `draft` with the workspace's most recent drafts (newest first)."""
    raise NotImplementedError
