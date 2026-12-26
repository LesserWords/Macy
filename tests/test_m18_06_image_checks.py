"""M18-06 S7 (#136): image-slot contract, pack limits, writer slots and deterministic checks."""

from __future__ import annotations

import inspect
import json
from typing import Any

import psycopg
import pytest
from pydantic import ValidationError

from engine import config, contracts
from engine.contracts import BrandProfile, ContentDraft, EditorialBrief
from engine.integrations.fakes import FakeLLM
from engine.production import write
from engine.production.rewrite import rewrite_draft
from engine.production.writer import write_draft_with_prompt
from engine.quality import checks
from engine.quality.evaluate import evaluate
from engine.services import estimate_monthly_cost
from engine.strategy.brief import synthesize_brief_with_prompt
from tests.test_writer import _seed_workspace_and_brief

DOC_ID = "00000000-0000-4000-8000-000000000001"
BRAND = BrandProfile(voice="Direct", positioning="Practical help for optical retail")
EVIDENCE = [
    {
        "id": DOC_ID,
        "title": "Optical retail grew 6.4%",
        "source_name": "IBGE",
        "source_role": "data",
        "url": "https://example.com/pmc",
        "fetch_status": "ok",
        "published_at": "2026-12-10",
        "summary": "Optical retail sales grew 6.4% in 12 months.",
        "facts": ["Optical retail sales grew 6.4% in 12 months."],
    }
]
OPPORTUNITY = {
    "title": "Inventory turnover for optical stores",
    "angle": "Free cash tied in slow frames",
    "funnel_stage": "mofu",
    "summary": "Slow frames hold cash.",
}
IMAGE_CHECKS = ("image_alt_text", "image_slot_count", "image_anchor", "image_aspect_ratio")


def _slot(slot_id: str, purpose: str = "inline", **over: Any) -> dict[str, Any]:
    return {
        "id": slot_id,
        "purpose": purpose,
        "prompt": f"Photo for {slot_id}: a tidy optical store shelf",
        "alt_text": f"Optical store shelf ({slot_id})",
        "aspect_ratio": "16:9",
    } | over


def _draft(slots: list[dict[str, Any]], body: str) -> ContentDraft:
    return ContentDraft.model_validate(
        {
            "title": "Inventory turnover",
            "meta_description": "m" * 130,
            "slug": "inventory-turnover",
            "body_md": body,
            "claims": [{"text": "Turnover matters", "kind": "analysis"}],
            "image_slots": slots,
        }
    )


def _brief(**over: Any) -> EditorialBrief:
    return EditorialBrief.model_validate(
        {
            "topic": "Inventory turnover",
            "target_audience": "Store owners",
            "primary_keyword": "inventory turnover",
            "angle": "Free cash",
            "cta_goal": "Book a review",
            "format": "blog",
        }
        | over
    )


def _image_report(draft: ContentDraft, brief: EditorialBrief) -> checks.DeterministicReport:
    assert "image_slots" in checks.DeterministicRunOptions.model_fields
    opts = checks.DeterministicRunOptions.model_validate(
        {"image_slots": {"min": 2, "max": 4, "require_hero": True}}
    )
    return checks.run(draft, brief=brief, locale="en-US", options=opts)


def _image_results(draft: ContentDraft, brief: EditorialBrief) -> dict[str, Any]:
    report = _image_report(draft, brief)
    assert set(IMAGE_CHECKS) <= set(report.checks), sorted(report.checks)
    return {name: report.checks[name] for name in IMAGE_CHECKS}


def test_image_contracts_and_pack_limits() -> None:
    assert "image_slots" in ContentDraft.model_fields
    assert "image_ideas" in EditorialBrief.model_fields
    assert hasattr(contracts, "ImageSlot")
    assert hasattr(contracts, "ImageIdea")
    slot = _draft([_slot("shelf")], "<!-- macy:image shelf -->").model_dump()["image_slots"][0]
    assert (slot["asset_url"], slot["style_notes"]) == (None, "")
    with pytest.raises(ValidationError):
        _draft([_slot("shelf", purpose="banner")], "")
    idea = {"section": "Why turnover matters", "purpose": "hero", "idea": "Owner at the counter"}
    assert _brief(image_ideas=[idea]).model_dump()["image_ideas"] == [idea]
    assert _brief().model_dump()["image_ideas"] == []
    limits = {
        slug: getattr(config.load_format_pack(slug), "image_slots", None)
        for slug in ("blog-short", "blog", "blog-long")
    }
    assert {k: v.model_dump() if v else None for k, v in limits.items()} == {
        "blog-short": {"min": 1, "max": 2, "require_hero": True},
        "blog": {"min": 2, "max": 4, "require_hero": True},
        "blog-long": {"min": 3, "max": 6, "require_hero": True},
    }


def test_alt_text_and_orphan_marker() -> None:
    body = "# T\n\n## A\n\n<!-- macy:image chart -->\n\n<!-- macy:image ghost -->\n"
    draft = _draft([_slot("hero", "hero"), _slot("chart", alt_text="")], body)
    got = _image_results(draft, _brief())
    assert got["image_alt_text"].passed is False
    assert got["image_anchor"].passed is False
    assert "ghost" in got["image_anchor"].detail
    assert all(got[name].severity != "critical" for name in IMAGE_CHECKS)
    assert _image_report(draft, _brief()).verdict == "PASS"


@pytest.mark.parametrize(
    ("slots", "body", "failing"),
    [
        # Alt text longer than 125 characters, or equal to the prompt.
        ([_slot("hero", "hero", alt_text="x" * 126), _slot("b")], "<!-- macy:image b -->", "alt"),
        (
            [_slot("hero", "hero", alt_text="Same", prompt="Same"), _slot("b")],
            "<!-- macy:image b -->",
            "alt",
        ),
        # blog needs 2-4 slots and a hero.
        ([_slot("hero", "hero")], "", "count"),
        ([_slot("a"), _slot("b")], "<!-- macy:image a -->\n<!-- macy:image b -->", "count"),
        (
            [_slot("hero", "hero")] + [_slot(f"s{i}") for i in range(4)],
            "".join(f"<!-- macy:image s{i} -->\n" for i in range(4)),
            "count",
        ),
        # Duplicate IDs, an inline slot without its marker, a marker for a hero.
        ([_slot("hero", "hero"), _slot("b"), _slot("b")], "<!-- macy:image b -->", "anchor"),
        ([_slot("hero", "hero"), _slot("b")], "no marker here", "anchor"),
        (
            [_slot("hero", "hero"), _slot("b")],
            "<!-- macy:image b -->\n<!-- macy:image hero -->",
            "anchor",
        ),
        # Aspect ratio outside 16:9, 4:3, 3:2, 1:1, 9:16.
        (
            [_slot("hero", "hero", aspect_ratio="21:9"), _slot("b")],
            "<!-- macy:image b -->",
            "ratio",
        ),
    ],
)
def test_each_image_check_fails_alone(slots: list[dict[str, Any]], body: str, failing: str) -> None:
    name = {
        "alt": "image_alt_text",
        "count": "image_slot_count",
        "anchor": "image_anchor",
        "ratio": "image_aspect_ratio",
    }[failing]
    got = _image_results(_draft(slots, f"# T\n\n{body}\n"), _brief())
    assert {n for n in IMAGE_CHECKS if not got[n].passed} == {name}


def test_valid_slots_pass_and_no_plan_skips_checks() -> None:
    body = "# T\n\n## A\n\n<!-- macy:image chart -->\n\n## B\n\n<!-- macy:image flow -->\n"
    slots = [
        _slot("hero", "hero"),
        _slot("chart"),
        _slot("flow", "diagram", aspect_ratio="4:3"),
        _slot("share", "social", aspect_ratio="1:1"),
    ]
    got = _image_results(_draft(slots, body), _brief())
    assert [n for n in IMAGE_CHECKS if not got[n].passed] == []
    # Image ideas but no slots: the writer dropped the plan.
    idea = {"section": "A", "purpose": "hero", "idea": "Shelf"}
    dropped = _image_results(_draft([], "# T\n\nBody\n"), _brief(image_ideas=[idea]))
    assert dropped["image_slot_count"].passed is False
    # No slots and no image ideas: image briefs were off, so nothing is checked.
    none = _image_report(_draft([], "# T\n\nBody\n"), _brief())
    assert not set(IMAGE_CHECKS) & set(none.checks)


def _fake_brief(**kwargs: Any) -> EditorialBrief:
    return synthesize_brief_with_prompt(
        opportunity=OPPORTUNITY,
        evidence_documents=EVIDENCE,
        keywords=[],
        brand_profile=BRAND,
        locale="en-US",
        llm_adapter=FakeLLM(),
        **kwargs,
    )


def _fake_draft(brief: EditorialBrief, **kwargs: Any) -> ContentDraft:
    return write_draft_with_prompt(
        brief=brief,
        evidence_documents=EVIDENCE,
        brand_profile=BRAND,
        locale="en-US",
        llm_adapter=FakeLLM(),
        **kwargs,
    )


def test_writer_returns_slots_within_pack() -> None:
    brief = _fake_brief()
    ideas = brief.model_dump().get("image_ideas") or []
    assert [i["purpose"] for i in ideas].count("hero") == 1
    draft = _fake_draft(brief)
    slots = draft.model_dump().get("image_slots") or []
    assert 2 <= len(slots) <= 4
    assert [s["purpose"] for s in slots].count("hero") == 1
    marked = {s["id"] for s in slots if s["purpose"] in ("inline", "diagram")}
    assert marked
    for slot_id in marked:
        assert draft.body_md.count(f"<!-- macy:image {slot_id} -->") == 1
    got = _image_results(draft, brief)
    assert [n for n in IMAGE_CHECKS if not got[n].passed] == []


def test_image_briefs_off() -> None:
    assert "image_briefs" in contracts.CampaignConfig.model_fields
    assert "image_briefs" in inspect.signature(write_draft_with_prompt).parameters
    assert "image_briefs" in inspect.signature(synthesize_brief_with_prompt).parameters
    brief_on = _brief(image_ideas=[{"section": "A", "purpose": "hero", "idea": "Shelf"}])
    # A model that returns slots anyway still gives a draft without them.
    canned = {
        "title": "Inventory turnover",
        "meta_description": "m" * 130,
        "slug": "inventory-turnover",
        "body_md": "# T\n\n<!-- macy:image b -->\n\nBody",
        "claims": [],
        "image_slots": [_slot("hero", "hero"), _slot("b")],
    }
    adapter = FakeLLM(FakeLLM.Settings(default_response=canned))
    kwargs: dict[str, Any] = {"image_briefs": False}
    off = write_draft_with_prompt(
        brief=brief_on,
        evidence_documents=[],
        brand_profile=BRAND,
        locale="en-US",
        llm_adapter=adapter,
        **kwargs,
    )
    assert "macy:image" not in off.body_md
    assert off.model_dump().get("image_slots") == []
    # A brief model that returns ideas anyway still gives a brief without them.
    brief_adapter = FakeLLM(FakeLLM.Settings(default_response=brief_on.model_dump(mode="json")))
    brief_off = synthesize_brief_with_prompt(
        opportunity=OPPORTUNITY,
        evidence_documents=EVIDENCE,
        keywords=[],
        brand_profile=BRAND,
        locale="en-US",
        llm_adapter=brief_adapter,
        **kwargs,
    )
    assert brief_off.model_dump().get("image_ideas") == []


def test_image_briefs_off_in_campaign_config(db_conn: psycopg.Connection[Any]) -> None:
    ctx = _seed_workspace_and_brief(db_conn, locale="pt-BR", market="BR")
    on = write(ctx["brief_row"], conn=db_conn, workspace_id=ctx["workspace_id"], offline=True)
    assert on["payload"].get("image_slots")
    db_conn.execute(
        "UPDATE campaigns SET config = config || '{\"image_briefs\": false}'::jsonb WHERE id = %s",
        (ctx["campaign_id"],),
    )
    off = write(ctx["brief_row"], conn=db_conn, workspace_id=ctx["workspace_id"], offline=True)
    assert off["payload"].get("image_slots") == []


class _IgnoresKeepSlots(FakeLLM):
    """A writer model that ignores `image_plan.keep_slots` and makes new slots."""

    def complete(self, prompt: str, schema: type[Any] | None = None) -> dict[str, Any]:
        return super().complete(prompt.replace('"keep_slots"', '"ignored_slots"'), schema)


def test_image_slots_survive_revision_and_rewrite(db_conn: psycopg.Connection[Any]) -> None:
    ctx = _seed_workspace_and_brief(db_conn, locale="pt-BR", market="BR")
    ws = ctx["workspace_id"]
    first = write(ctx["brief_row"], conn=db_conn, workspace_id=ws, offline=True)
    assert first["payload"].get("image_slots")
    # An editor changed the hero prompt and delivered its image (S8) on revision 0.
    db_conn.execute(
        """
        UPDATE drafts SET payload = jsonb_set(jsonb_set(payload,
            '{image_slots,0,prompt}', '"Edited by the editor"'),
            '{image_slots,0,asset_url}', '"https://cdn.example.com/hero.png"')
        WHERE id = %s
        """,
        (first["id"],),
    )
    stored = db_conn.execute("SELECT payload FROM drafts WHERE id = %s", (first["id"],))
    edited_slots = stored.fetchone()[0]["image_slots"]  # type: ignore[index]
    revised = write(
        ctx["brief_row"],
        ["Shorter intro"],
        conn=db_conn,
        workspace_id=ws,
        offline=True,
        llm_adapter=_IgnoresKeepSlots(),
    )
    assert int(revised["revision"]) == 1
    assert revised["payload"]["image_slots"] == edited_slots
    for slot in revised["payload"]["image_slots"]:
        if slot["purpose"] in ("inline", "diagram"):
            assert f"<!-- macy:image {slot['id']} -->" in revised["payload"]["body_md"]

    original = ContentDraft.model_validate(first["payload"])
    rewritten = rewrite_draft(original, mode="improve", locale="pt-BR")
    assert rewritten.model_dump(mode="json").get("image_slots") == first["payload"]["image_slots"]


class _CapturingLLM(FakeLLM):
    def __init__(self) -> None:
        super().__init__()
        self.prompts: list[str] = []

    def complete(self, prompt: str, schema: type[Any] | None = None) -> dict[str, Any]:
        self.prompts.append(prompt)
        return super().complete(prompt, schema)


def test_evaluator_input_has_image_slots() -> None:
    brief = _fake_brief()
    draft = _fake_draft(brief)
    slots = draft.model_dump(mode="json").get("image_slots")
    assert slots
    spy = _CapturingLLM()
    evaluate(draft, brief, EVIDENCE, llm_adapter=spy, brand_profile=BRAND, locale="en-US")
    sent = [p for p in spy.prompts if '"image_slots"' in p]
    assert sent, "the evaluator input must carry image_slots"
    assert json.dumps(slots[0]["id"]) in sent[0]


def test_estimate_includes_image_briefs() -> None:
    base = estimate_monthly_cost(
        3, candidate_themes_count=20, research_depth="deep", image_briefs=False
    )
    assert str(base) == "58.50"
    # Image briefs are on by default and add 12.5% to the per-article part (design §9).
    with_images = estimate_monthly_cost(3, candidate_themes_count=20, research_depth="deep")
    assert str(with_images) == "61.31"


def test_rewrite_restores_slots_a_model_dropped() -> None:
    original = _draft([_slot("hero", "hero"), _slot("b")], "# T\n\n<!-- macy:image b -->\n")
    no_slots = original.model_dump(mode="json", exclude={"image_slots"})
    adapter = FakeLLM(FakeLLM.Settings(default_response=no_slots))
    rewritten = rewrite_draft(original, mode="improve", locale="en-US", llm_adapter=adapter)
    assert rewritten.image_slots == original.image_slots


def test_evaluate_keeps_given_image_limits_and_fills_pack_ones() -> None:
    draft = _draft([_slot("hero", "hero")], "# T\n\nBody.\n")

    def image_count_findings(options: dict[str, Any]) -> list[str]:
        report = evaluate(
            draft,
            format_slug="blog",
            deterministic_only=True,
            options=checks.DeterministicRunOptions.model_validate(options),
        )
        return [f.detail for f in report.findings if f.criterion == "image_slot_count"]

    own = {"min": 1, "max": 1, "require_hero": True}
    assert image_count_findings({"min_words": 1, "max_words": 900, "image_slots": own}) == []
    # Word bounds given but no image limits: the blog pack's 2-4 apply.
    assert image_count_findings({"min_words": 1, "max_words": 900})


def test_model_cannot_set_asset_url() -> None:
    """asset_url changes only through update_image_slot (ADR-048 §6), never from model output."""
    schema = json.dumps(ContentDraft.model_json_schema())
    assert "asset_url" not in schema
    injected = _slot("hero", "hero", asset_url="javascript:alert(1)")
    canned = {
        "title": "Inventory turnover",
        "meta_description": "m" * 130,
        "slug": "inventory-turnover",
        "body_md": "# T\n\nBody",
        "claims": [],
        "image_slots": [injected],
    }
    adapter = FakeLLM(FakeLLM.Settings(default_response=canned))
    draft = write_draft_with_prompt(
        brief=_brief(),
        evidence_documents=[],
        brand_profile=BRAND,
        locale="en-US",
        llm_adapter=adapter,
    )
    assert [slot.asset_url for slot in draft.image_slots] == [None]
    original = _draft([_slot("hero", "hero")], "# T\n")
    rewritten = rewrite_draft(original, mode="improve", locale="en-US", llm_adapter=adapter)
    assert [slot.asset_url for slot in rewritten.image_slots] == [None]


def test_rewrite_takes_only_prompt_and_alt_text_from_the_model() -> None:
    delivered = "https://cdn.example.com/hero.png"
    original = _draft(
        [_slot("hero", "hero", asset_url=delivered), _slot("b")], "# T\n\n<!-- macy:image b -->\n"
    )
    model_slots = [
        _slot("hero", "hero", prompt="New hero prompt", alt_text="New alt", aspect_ratio="1:1"),
        _slot("extra"),
    ]
    reply = original.model_dump(mode="json") | {"image_slots": model_slots}
    adapter = FakeLLM(FakeLLM.Settings(default_response=reply))
    rewritten = rewrite_draft(original, mode="improve", locale="en-US", llm_adapter=adapter)
    hero, inline = (s.model_dump() for s in rewritten.image_slots)
    assert [hero["id"], inline["id"]] == ["hero", "b"]
    assert (hero["prompt"], hero["alt_text"]) == ("New hero prompt", "New alt")
    assert (hero["asset_url"], hero["aspect_ratio"]) == (delivered, "16:9")
    assert inline == original.image_slots[1].model_dump()


def test_image_checks_skip_when_campaign_switch_is_off() -> None:
    brief = _brief(image_ideas=[{"section": "A", "purpose": "hero", "idea": "Shelf"}])
    draft = _draft([], "# T\n\nBody\n")
    opts = checks.DeterministicRunOptions.model_validate(
        {"image_slots": {"min": 2, "max": 4, "require_hero": True}}
    )
    report = checks.run(
        draft, brief=brief, campaign_config={"image_briefs": False}, locale="en-US", options=opts
    )
    assert not [name for name in report.checks if name.startswith("image_")]


def test_image_anchor_flags_slot_ids_outside_the_id_pattern() -> None:
    draft = _draft([_slot("Hero Image", "hero"), _slot("b")], "# T\n\n<!-- macy:image b -->\n")
    result = checks.check_image_anchor(draft)
    assert not result.passed
    assert "Hero Image" in result.detail


def test_rewrite_of_a_slotless_draft_drops_model_asset_urls() -> None:
    original = _draft([], "# T\n")
    reply = original.model_dump(mode="json") | {
        "image_slots": [_slot("hero", "hero", asset_url="javascript:alert(1)")]
    }
    adapter = FakeLLM(FakeLLM.Settings(default_response=reply))
    rewritten = rewrite_draft(original, mode="improve", locale="en-US", llm_adapter=adapter)
    assert [slot.asset_url for slot in rewritten.image_slots] == [None]


def test_rewrite_keeps_alt_text_a_model_leaves_empty() -> None:
    original = _draft([_slot("hero", "hero", alt_text="Original alt")], "# T\n")
    reply = original.model_dump(mode="json") | {"image_slots": [_slot("hero", "hero", alt_text="")]}
    adapter = FakeLLM(FakeLLM.Settings(default_response=reply))
    rewritten = rewrite_draft(original, mode="improve", locale="en-US", llm_adapter=adapter)
    assert rewritten.image_slots[0].alt_text == "Original alt"
