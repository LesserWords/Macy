"""M18-06 S2: review findings reach Draft Studio with severity, route and quote (ADR-048)."""

from __future__ import annotations

import uuid
from typing import Any

import psycopg
import pytest
from starlette.testclient import TestClient

from engine import db, passwords, services
from engine.contracts import Finding
from engine.integrations.fakes import FakeLLM
from tests.test_evaluator import _seed_draft_bundle

PASSWORD = "AnchorPass!2026"  # noqa: S105
QUOTE = "Our customers love it"
RUBRIC_QUOTE = "Tighten this opening line"


class _QuotingLLM(FakeLLM):
    """Rubric passes with one quoted minor finding; the reviewer flags an invented testimonial."""

    def complete(self, prompt: str, schema: type[Any] | None = None) -> dict[str, Any]:
        name = getattr(schema, "__name__", "")
        if name == "QualityReport":
            finding = {
                "criterion": "clarity_and_structure",
                "severity": "minor",
                "detail": "The opening is slow.",
                "responsible_module": "write",
                "quote": RUBRIC_QUOTE,
            }
            return {"verdict": "PASS", "score": 90.0, "findings": [finding]}
        if name == "ReviewReport":
            finding = {
                "criterion": "invented_experience",
                "severity": "minor",
                "detail": f'"{QUOTE}" - no evidence backs this testimonial',
                "responsible_module": "research",
                "quote": QUOTE,
            }
            return {"verdict": "REVISION", "findings": [finding], "human_input_notes": []}
        return super().complete(prompt, schema)


def test_review_findings_with_quote(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    """The stored review finding keeps its quote; GET /drafts/{id} returns severity and route."""
    from engine.api.app import create_api_app

    ctx = _seed_draft_bundle(db_conn)
    ws_id, user_id = ctx["workspace_id"], ctx["user_id"]
    draft_id = uuid.UUID(str(ctx["draft_row"]["id"]))
    services.evaluate_draft(
        db_conn, workspace_id=ws_id, draft_id=draft_id, user_id=user_id, llm_adapter=_QuotingLLM()
    )
    stored = db.get_review_report(db_conn, workspace_id=ws_id, draft_id=draft_id)
    assert stored is not None
    assert stored["findings"][0].get("quote") == QUOTE

    user = db.get_user_by_id(db_conn, user_id=user_id)
    assert user is not None
    db.set_user_password_hash(
        db_conn, user_id=user_id, password_hash=passwords.hash_password(PASSWORD)
    )
    db_conn.commit()
    monkeypatch.setenv("APP_ENV", "development")
    with TestClient(create_api_app()) as client:
        login = {"email": user["email"], "password": PASSWORD}
        assert client.post("/api/v1/auth/login", json=login).status_code == 200
        view = client.get(f"/api/v1/drafts/{draft_id}?workspace_id={ws_id}")

    assert view.status_code == 200
    body = view.json()
    review = body["review"]["findings"]
    assert [(f["criterion"], f["severity"], f["responsible_module"]) for f in review] == [
        ("invented_experience", "critical", "write")
    ]
    assert review[0]["quote"] == QUOTE
    rubric = [f for f in body["checklist"]["findings"] if f["criterion"] == "clarity_and_structure"]
    assert rubric[0]["quote"] == RUBRIC_QUOTE


class _CapturingWriterLLM(FakeLLM):
    """FakeLLM that records the writer prompts of a revision."""

    def __init__(self) -> None:
        super().__init__()
        self.write_prompts: list[str] = []

    def complete(self, prompt: str, schema: type[Any] | None = None) -> dict[str, Any]:
        if getattr(schema, "__name__", "") == "ContentDraft":
            self.write_prompts.append(prompt)
        return super().complete(prompt, schema)


def test_revision_tells_the_writer_which_passage(db_conn: psycopg.Connection[Any]) -> None:
    """A finding's quote reaches the writer's input, so the revision fixes that passage."""
    from tests.test_evaluator import _extract_input_json

    ctx = _seed_draft_bundle(db_conn)
    llm = _CapturingWriterLLM()
    services.revise_draft(
        db_conn,
        workspace_id=ctx["workspace_id"],
        brief_id=uuid.UUID(str(ctx["brief_row"]["id"])),
        user_id=ctx["user_id"],
        findings=[
            {
                "criterion": "invented_experience",
                "severity": "critical",
                "detail": "No evidence backs this testimonial.",
                "responsible_module": "write",
                "quote": QUOTE,
            },
            Finding(
                criterion="voice_drift",
                severity="minor",
                detail="Off brand voice.",
                responsible_module="write",
                quote=RUBRIC_QUOTE,
            ),
            {"criterion": "word_count", "severity": "major", "detail": "Too short."},
        ],
        llm_adapter=llm,
    )
    sent = _extract_input_json(llm.write_prompts[-1])["findings"]
    assert [f.get("quote") for f in sent] == [QUOTE, RUBRIC_QUOTE, None]


def test_writer_quote_is_trimmed_and_capped() -> None:
    """A quote reaches the writer stripped and at most 500 characters; a blank one is dropped."""
    from engine.production.writer import _normalize_finding_entry

    base = {"criterion": "voice_drift", "detail": "Off voice."}
    assert _normalize_finding_entry({**base, "quote": "  Our customers love it \n"}).get(
        "quote"
    ) == ("Our customers love it")
    assert "quote" not in _normalize_finding_entry({**base, "quote": "   "})
    assert len(_normalize_finding_entry({**base, "quote": "x" * 900}).get("quote", "")) == 500
