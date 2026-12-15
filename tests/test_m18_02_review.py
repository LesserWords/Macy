"""M18-02: isolated editorial review stage between the rubric PASS and Gate 2."""

from __future__ import annotations

import json
import uuid
from datetime import date
from typing import Any

import psycopg

from engine import db, services
from engine.contracts import ResearchRecord
from engine.integrations.fakes import FakeLLM
from tests.test_evaluator import _seed_draft_bundle

INVENTED = {
    "criterion": "invented_experience",
    "severity": "minor",
    "detail": '"nossos clientes relatam" - no evidence backs this testimonial',
    "responsible_module": "research",
}


class _ScriptedReviewLLM(FakeLLM):
    """FakeLLM that answers the review stage from a script and records its prompts."""

    def __init__(self, reviews: list[dict[str, Any]]) -> None:
        super().__init__()
        self.reviews = reviews
        self.review_prompts: list[str] = []

    def complete(self, prompt: str, schema: type[Any] | None = None) -> dict[str, Any]:
        if getattr(schema, "__name__", "") == "ReviewReport":
            self.review_prompts.append(prompt)
            return self.reviews.pop(0) if len(self.reviews) > 1 else self.reviews[0]
        return super().complete(prompt, schema)


class _CountingSearch:
    def __init__(self) -> None:
        self.calls = 0

    def healthcheck(self) -> None:
        return None

    def search(
        self, query: str, locale: str, market: str, since: date | None = None
    ) -> list[ResearchRecord]:
        del locale, market, since
        self.calls += 1
        return [
            ResearchRecord(
                headline=f"Result {i} for {query}",
                source="example",
                url=f"https://example.com/{i}",
                summary="## Como fazer\nPasso a passo com exemplos.",
                source_type="search",
            )
            for i in range(5)
        ]


def _ids(ctx: dict[str, Any]) -> tuple[uuid.UUID, uuid.UUID, uuid.UUID]:
    return ctx["workspace_id"], ctx["user_id"], uuid.UUID(str(ctx["draft_row"]["id"]))


def test_invented_experience_is_sent_back_to_the_writer(
    db_conn: psycopg.Connection[Any],
) -> None:
    ctx = _seed_draft_bundle(db_conn)
    ws_id, user_id, draft_id = _ids(ctx)
    llm = _ScriptedReviewLLM(
        [
            {"verdict": "PASS", "findings": [INVENTED], "human_input_notes": []},
            {"verdict": "PASS", "findings": [], "human_input_notes": []},
        ]
    )

    result = services.evaluate_and_route_draft(
        db_conn, workspace_id=ws_id, draft_id=draft_id, user_id=user_id, llm_adapter=llm
    )

    assert result["verdict"] == "PASS"
    assert [h["route"] for h in result["history"]] == ["write", "pass"]
    first = db.get_review_report(db_conn, workspace_id=ws_id, draft_id=draft_id)
    assert first is not None and first["verdict"] == "revision"
    assert first["findings"][0]["severity"] == "critical"
    assert first["findings"][0]["responsible_module"] == "write"
    final = db.get_draft(db_conn, workspace_id=ws_id, draft_id=result["final_draft_id"])
    assert final is not None and final["revision"] == 1


def test_clean_draft_reaches_gate_2_with_its_review_report(
    db_conn: psycopg.Connection[Any],
) -> None:
    ctx = _seed_draft_bundle(db_conn)
    ws_id, user_id, draft_id = _ids(ctx)
    note = "Ask one store owner how long frames stay in stock"
    llm = _ScriptedReviewLLM([{"verdict": "PASS", "findings": [], "human_input_notes": [note]}])

    outcome = services.evaluate_draft(
        db_conn, workspace_id=ws_id, draft_id=draft_id, user_id=user_id, llm_adapter=llm
    )

    assert outcome["draft"]["status"] == "pass"
    stored = db.get_review_report(db_conn, workspace_id=ws_id, draft_id=draft_id)
    assert stored is not None
    assert stored["verdict"] == "pass"
    assert stored["human_input_notes"] == [note]
    assert str(stored["prompt_version"]).startswith("review.md:")
    review_usage = [u for u in db.list_usage(db_conn, workspace_id=ws_id) if u["stage"] == "review"]
    assert len(review_usage) == 1
    assert "Blog Article Writing Guide" not in llm.review_prompts[0]
    assert "Senior Editorial Reviewer" in llm.review_prompts[0]
    bundle = services.get_draft_review_bundle(
        db_conn, workspace_id=ws_id, draft_id=draft_id, user_id=user_id
    )
    assert bundle["review_report"]["human_input_notes"] == [note]


def test_review_shares_the_revision_cap(db_conn: psycopg.Connection[Any]) -> None:
    ctx = _seed_draft_bundle(db_conn)
    ws_id, user_id, draft_id = _ids(ctx)
    llm = _ScriptedReviewLLM([{"verdict": "REVISION", "findings": [INVENTED]}])

    result = services.evaluate_and_route_draft(
        db_conn, workspace_id=ws_id, draft_id=draft_id, user_id=user_id, llm_adapter=llm
    )

    assert result["surfaced_to_owner"] is True
    assert result["status"] == "pass"
    drafts = db.list_drafts(db_conn, workspace_id=ws_id, brief_id=ctx["brief_row"]["id"])
    assert [int(d["revision"]) for d in drafts] == [2, 1, 0]


def test_serp_digest_is_skipped_without_a_search_plugin(
    db_conn: psycopg.Connection[Any],
) -> None:
    ctx = _seed_draft_bundle(db_conn)
    ws_id, user_id, draft_id = _ids(ctx)
    serp_gap = {**INVENTED, "criterion": "serp_gap", "detail": "Competitors cover lens care"}
    llm = _ScriptedReviewLLM([{"verdict": "REVISION", "findings": [serp_gap]}])

    services.evaluate_draft(
        db_conn,
        workspace_id=ws_id,
        draft_id=draft_id,
        user_id=user_id,
        offline=True,
        llm_adapter=llm,
    )

    stored = db.get_review_report(db_conn, workspace_id=ws_id, draft_id=draft_id)
    assert stored is not None and stored["serp_digest"] is None
    assert stored["verdict"] == "pass"
    assert stored["findings"] == []
    assert '"serp_digest": null' in llm.review_prompts[0]


def test_serp_digest_uses_top_three_results_and_the_cache(
    db_conn: psycopg.Connection[Any],
) -> None:
    first = _seed_draft_bundle(db_conn)
    ws_id, user_id, draft_id = _ids(first)
    search = _CountingSearch()
    llm = _ScriptedReviewLLM([{"verdict": "PASS", "findings": []}])

    services.evaluate_and_route_draft(
        db_conn,
        workspace_id=ws_id,
        draft_id=draft_id,
        user_id=user_id,
        llm_adapter=llm,
        news_search_adapter=search,
    )
    again = db.create_next_draft_revision(
        db_conn,
        workspace_id=ws_id,
        brief_id=uuid.UUID(str(first["brief_row"]["id"])),
        prompt_version="write_blog.md:test",
        schema_version=1,
        payload=first["draft_row"]["payload"],
        claims=db.list_draft_claims(db_conn, workspace_id=ws_id, draft_id=draft_id),
    )
    services.evaluate_and_route_draft(
        db_conn,
        workspace_id=ws_id,
        draft_id=uuid.UUID(str(again["id"])),
        user_id=user_id,
        llm_adapter=llm,
        news_search_adapter=search,
    )

    stored = db.get_review_report(db_conn, workspace_id=ws_id, draft_id=draft_id)
    assert stored is not None
    digest = stored["serp_digest"]
    assert len(digest["results"]) == 3
    assert digest["results"][0]["headings"] == ["Como fazer"]
    assert search.calls == 1
    sent = json.loads(llm.review_prompts[0].rsplit("\n\nInput:\n", 1)[-1])
    assert len(sent["serp_digest"]) == 3


class _BrokenSearch(_CountingSearch):
    def search(
        self, query: str, locale: str, market: str, since: date | None = None
    ) -> list[ResearchRecord]:
        msg = "search provider down"
        raise RuntimeError(msg)


def test_failed_serp_search_does_not_block_the_review(db_conn: psycopg.Connection[Any]) -> None:
    ctx = _seed_draft_bundle(db_conn)
    ws_id, user_id, draft_id = _ids(ctx)
    llm = _ScriptedReviewLLM([{"verdict": "PASS", "findings": []}])

    result = services.evaluate_and_route_draft(
        db_conn,
        workspace_id=ws_id,
        draft_id=draft_id,
        user_id=user_id,
        llm_adapter=llm,
        news_search_adapter=_BrokenSearch(),
    )

    assert result["verdict"] == "PASS"
    stored = db.get_review_report(db_conn, workspace_id=ws_id, draft_id=draft_id)
    assert stored is not None and stored["serp_digest"] is None


def test_review_reject_returns_the_topic_to_the_pool(db_conn: psycopg.Connection[Any]) -> None:
    ctx = _seed_draft_bundle(db_conn)
    ws_id, user_id, draft_id = _ids(ctx)
    llm = _ScriptedReviewLLM([{"verdict": "REJECT", "findings": []}])

    result = services.evaluate_and_route_draft(
        db_conn, workspace_id=ws_id, draft_id=draft_id, user_id=user_id, llm_adapter=llm
    )

    assert result["verdict"] == "REJECT"
    assert result["topic_returned_to_pool"] is True
