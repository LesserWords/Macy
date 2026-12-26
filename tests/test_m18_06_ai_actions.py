"""M18-06 S3a: Send to AI assembles one prompt per draft action and previews its cost (ADR-047)."""

from __future__ import annotations

import hashlib
import json
import math
import uuid
from decimal import Decimal
from typing import Any

import psycopg
import pytest
from starlette.testclient import TestClient

from engine import db, llm, passwords, services
from engine.contracts import ContentDraft
from engine.integrations.fakes import FakeLLM
from engine.production import rewrite
from tests.test_evaluator import _seed_draft_bundle

PASSWORD = "SendToAiPass!2026"  # noqa: S105
QUALITY_QUOTE = "Tighten this opening line"
REVIEW_QUOTE = "Our customers love it"
WRITE_MODEL = "anthropic/claude-opus-5.6"  # OpenRouter default for stage "write"


def _bed(conn: psycopg.Connection[Any]) -> dict[str, Any]:
    """A written draft with one quality and one review finding, plus an editor and a viewer."""
    ctx = _seed_draft_bundle(conn)
    ws_id, owner = ctx["workspace_id"], ctx["user_id"]
    draft_id = uuid.UUID(str(ctx["draft_row"]["id"]))
    finding = {"severity": "minor", "responsible_module": "write"}
    db.upsert_quality_report(
        conn,
        workspace_id=ws_id,
        draft_id=draft_id,
        verdict="pass",
        score=Decimal("90"),
        checks={},
        findings=[
            {
                **finding,
                "criterion": "clarity_and_structure",
                "detail": "The opening is slow.",
                "quote": QUALITY_QUOTE,
            }
        ],
        evaluator_model="fake-eval",
        prompt_version="evaluate.md:v1",
    )
    db.upsert_review_report(
        conn,
        workspace_id=ws_id,
        draft_id=draft_id,
        verdict="revision",
        findings=[
            {
                **finding,
                "criterion": "invented_experience",
                "detail": "No evidence backs this testimonial.",
                "quote": REVIEW_QUOTE,
            }
        ],
        human_input_notes=[],
        sameness={},
        serp_digest=None,
        reviewer_model="fake-review",
        prompt_version="review.md:v1",
    )
    services.set_enabled_capabilities(
        conn,
        workspace_id=ws_id,
        user_id=owner,
        enabled_capabilities=["core-compliance", "editorial-pipeline", "team-collab"],
    )
    for role in ("editor", "viewer"):
        email = f"ai-{role}-{uuid.uuid4().hex[:6]}@example.com"
        user = db.create_or_get_user(conn, email=email)
        services.set_workspace_member_role(
            conn, workspace_id=ws_id, actor_user_id=owner, target_user_id=user["user_id"], role=role
        )
        db.set_user_password_hash(
            conn, user_id=user["user_id"], password_hash=passwords.hash_password(PASSWORD)
        )
        ctx[role] = {"user_id": user["user_id"], "email": email}
    conn.commit()
    ctx["draft_id"] = draft_id
    return ctx


class _RecordingLLM(FakeLLM):
    """A non-OpenRouter adapter that keeps the exact prompt text it was sent."""

    def __init__(self) -> None:
        super().__init__()
        self.prompts: list[str] = []

    def complete(self, prompt: str, schema: type[Any] | None = None) -> dict[str, Any]:
        self.prompts.append(prompt)
        return super().complete(prompt, schema)


def _preview(conn: psycopg.Connection[Any], bed: dict[str, Any], **kwargs: Any) -> dict[str, Any]:
    return services.build_ai_action(
        conn,
        workspace_id=bed["workspace_id"],
        draft_id=bed["draft_id"],
        user_id=bed["editor"]["user_id"],
        **kwargs,
    )


def _paid_row(  # noqa: PLR0913
    conn: psycopg.Connection[Any],
    ws_id: uuid.UUID,
    *,
    model: str = WRITE_MODEL,
    vendor: str = "openrouter",
    cost: str = "0.020000",
    tokens: tuple[int, int] = (1000, 1000),
) -> uuid.UUID:
    return db.record_usage(
        conn,
        workspace_id=ws_id,
        stage="write",
        kind="llm",
        vendor=vendor,
        model=model,
        input_tokens=tokens[0],
        output_tokens=tokens[1],
        cost_usd=Decimal(cost),
    )


@pytest.mark.parametrize(
    ("kind", "extra"),
    [
        ("apply_findings", {"findings": [{"source": "quality", "index": 0}]}),
        ("change_request", {"instructions": "Make the intro shorter."}),
        ("improve", {}),
        ("simplify", {}),
        ("seo_optimize", {}),
        ("adapt_brand", {}),
    ],
)
def test_build_ai_action_kinds(
    db_conn: psycopg.Connection[Any], kind: str, extra: dict[str, Any]
) -> None:
    """Every draft kind assembles the rewrite template with the saved draft as input."""
    bed = _bed(db_conn)
    saved = db.get_draft(db_conn, workspace_id=bed["workspace_id"], draft_id=bed["draft_id"])
    assert saved is not None
    template, version = rewrite.get_rewrite_prompt_and_version()

    out = _preview(db_conn, bed, kind=kind, **extra)

    assert (out["kind"], out["template_id"], out["prompt_version"]) == (
        kind,
        "rewrite_draft",
        version,
    )
    assert out["input"]["rewrite_mode"] == kind
    assert out["input"]["locale"] == "pt-BR"
    assert out["input"]["draft"]["body_md"] == saved["payload"]["body_md"]
    assert out["input"]["brand_rules"]["voice"]
    assert out["input"]["brief_summary"]["topic"] == bed["brief_row"]["payload"]["topic"]
    assert out["prompt_text"].startswith(template)
    assert out["output_schema"]["title"] == "ContentDraft"
    if kind == "apply_findings":
        assert out["input"]["findings"] == [
            {
                "criterion": "clarity_and_structure",
                "severity": "minor",
                "detail": "The opening is slow.",
                "quote": QUALITY_QUOTE,
            }
        ]
    if kind == "change_request":
        assert out["input"]["instructions"] == "Make the intro shorter."
    if kind == "adapt_brand":
        assert out["input"]["target_brand"]["voice"] == out["input"]["brand_rules"]["voice"]
        assert out["input"]["target_industry"]
    else:
        assert "target_brand" not in out["input"]


def test_chat_prompt_matches_server_assembly(db_conn: psycopg.Connection[Any]) -> None:
    """Preview text = template, blank line, `Input:`, JSON input with the passage and saved body."""
    bed = _bed(db_conn)
    edited = "# Novo começo\n\nUm parágrafo editado à mão.\n\nUm parágrafo editado à mão."
    services.edit_draft(
        db_conn,
        workspace_id=bed["workspace_id"],
        draft_id=bed["draft_id"],
        user_id=bed["editor"]["user_id"],
        changes={"body_md": edited},
    )
    passage = {"text": "Um parágrafo editado à mão.", "occurrence": 1}
    template, _ = rewrite.get_rewrite_prompt_and_version()

    out = _preview(
        db_conn, bed, kind="change_request", instructions="shorter intro", passage=passage
    )

    expected = f"{template}\n\nInput:\n{json.dumps(out['input'], ensure_ascii=False)}"
    assert out["prompt_text"] == expected
    recorder = _RecordingLLM()
    llm.structured_call(
        stage="write",
        model_cls=ContentDraft,
        prompt=template,
        input=out["input"],
        plugin=recorder,
        prompt_version=out["prompt_version"],
    )
    assert recorder.prompts == [out["prompt_text"]]
    assert out["input"]["passage"] == passage
    assert out["input"]["instructions"] == "shorter intro"
    assert out["input"]["draft"]["body_md"] == edited
    assert out["base_body_sha256"] == hashlib.sha256(edited.encode("utf-8")).hexdigest()


def test_apply_findings_takes_review_and_quality_refs(db_conn: psycopg.Connection[Any]) -> None:
    """Findings are chosen by source and index from the stored reports, never from the client."""
    bed = _bed(db_conn)

    out = _preview(
        db_conn,
        bed,
        kind="apply_findings",
        findings=[{"source": "review", "index": 0}, {"source": "quality", "index": 0}],
    )

    assert [f["quote"] for f in out["input"]["findings"]] == [REVIEW_QUOTE, QUALITY_QUOTE]


@pytest.mark.parametrize(
    ("kwargs", "message"),
    [
        ({"kind": "revise_brief"}, "build_brief_ai_action"),
        ({"kind": "regenerate_brief"}, "build_brief_ai_action"),
        ({"kind": "rewrite_everything"}, "Unknown draft AI action"),
        ({"kind": "apply_findings"}, "Choose one or more findings"),
        (
            {"kind": "apply_findings", "findings": [{"source": "quality", "index": 5}]},
            "No quality finding 5",
        ),
        (
            {"kind": "apply_findings", "findings": [{"source": "claims", "index": 0}]},
            "No claims finding 0",
        ),
        (
            {"kind": "improve", "findings": [{"source": "quality", "index": 0}]},
            "only with apply_findings",
        ),
        ({"kind": "change_request"}, "Say what to change"),
        ({"kind": "change_request", "instructions": "   "}, "Say what to change"),
        ({"kind": "improve", "passage": {"text": " ", "occurrence": 0}}, "needs its text"),
        ({"kind": "improve", "passage": {"text": "x", "occurrence": -1}}, "0 or more"),
    ],
)
def test_build_ai_action_rejects_invalid(
    db_conn: psycopg.Connection[Any], kwargs: dict[str, Any], message: str
) -> None:
    """Brief kinds, misplaced or missing findings, missing instructions, bad passages."""
    bed = _bed(db_conn)
    with pytest.raises(ValueError, match=message):
        _preview(db_conn, bed, **kwargs)


def test_preview_of_other_workspace_draft_is_not_found(db_conn: psycopg.Connection[Any]) -> None:
    """A draft of another workspace is not found; nothing about it leaks."""
    bed = _bed(db_conn)
    other = _bed(db_conn)
    with pytest.raises(LookupError):
        services.build_ai_action(
            db_conn,
            workspace_id=bed["workspace_id"],
            draft_id=other["draft_id"],
            user_id=bed["editor"]["user_id"],
            kind="improve",
        )


def test_preview_estimate_from_ledger(db_conn: psycopg.Connection[Any]) -> None:
    """Estimate = (prompt/4 + 1.1 x body/4 tokens) x 90-day paid rate of the write model."""
    bed = _bed(db_conn)
    ws_id = bed["workspace_id"]
    _paid_row(db_conn, ws_id)
    _paid_row(db_conn, ws_id)
    old = _paid_row(db_conn, ws_id, cost="9.000000")
    with db_conn.cursor() as cur:
        cur.execute(
            "UPDATE usage_ledger SET created_at = now() - interval '91 days' WHERE id = %s", (old,)
        )
    _paid_row(db_conn, ws_id, model="other/model", cost="5.000000")
    db_conn.commit()

    out = _preview(db_conn, bed, kind="improve")

    draft_json = json.dumps(out["input"]["draft"], ensure_ascii=False)
    tokens_in = math.ceil(len(out["prompt_text"]) / 4)
    tokens_out = math.ceil(Decimal(math.ceil(len(draft_json) / 4)) * Decimal("1.1"))
    est = out["estimate"]
    assert (est["status"], est["calls"], est["vendor"], est["model"]) == (
        "estimated",
        2,
        "openrouter",
        WRITE_MODEL,
    )
    assert (est["tokens_in"], est["tokens_out"]) == (tokens_in, tokens_out)
    expected = (Decimal(tokens_in + tokens_out) * Decimal("0.00001")).quantize(Decimal("0.000001"))
    assert est["cost_usd"] == str(expected)
    spend = db.get_monthly_spend(db_conn, workspace_id=ws_id).quantize(Decimal("0.01"))
    assert out["budget"] == {
        "monthly_cap_usd": "100.00",
        "monthly_spend_usd": str(spend),
        "monthly_remaining_usd": str(Decimal("100.00") - spend),
    }


def test_estimate_falls_back_to_any_model_of_the_vendor(db_conn: psycopg.Connection[Any]) -> None:
    """With no paid row for the write model, any model of the vendor for the stage is used."""
    bed = _bed(db_conn)
    _paid_row(db_conn, bed["workspace_id"], model="other/model", cost="0.040000")
    db_conn.commit()

    est = _preview(db_conn, bed, kind="improve")["estimate"]

    assert (est["status"], est["calls"]) == ("estimated", 1)
    rate = Decimal("0.00002")
    expected = (Decimal(est["tokens_in"] + est["tokens_out"]) * rate).quantize(Decimal("0.000001"))
    assert est["cost_usd"] == str(expected)


def test_estimate_ignores_free_rows(db_conn: psycopg.Connection[Any]) -> None:
    """Custom and fake rows at US$ 0 do not lower the OpenRouter rate."""
    bed = _bed(db_conn)
    ws_id = bed["workspace_id"]
    _paid_row(db_conn, ws_id, cost="0.010000")
    for vendor in ("custom", "fake", "openrouter"):
        _paid_row(db_conn, ws_id, vendor=vendor, cost="0", tokens=(90_000, 90_000))
    db_conn.commit()

    est = _preview(db_conn, bed, kind="simplify")["estimate"]

    assert est["calls"] == 1
    rate = Decimal("0.000005")
    expected = (Decimal(est["tokens_in"] + est["tokens_out"]) * rate).quantize(Decimal("0.000001"))
    assert est["cost_usd"] == str(expected)


def test_unknown_estimate_needs_confirm(db_conn: psycopg.Connection[Any]) -> None:
    """No paid history gives `unknown`; an `llm` that reports no cost gives `not_tracked`."""
    bed = _bed(db_conn)
    ws_id = bed["workspace_id"]

    est = _preview(db_conn, bed, kind="improve")["estimate"]
    assert (est["status"], est["cost_usd"], est["calls"]) == ("unknown", None, 0)

    _paid_row(db_conn, ws_id)
    db.upsert_workspace_integration(
        db_conn,
        workspace_id=ws_id,
        port="llm",
        plugin="fake",
        settings={},
        secrets=None,
        updated_by=bed["user_id"],
    )
    db_conn.commit()

    est = _preview(db_conn, bed, kind="improve")["estimate"]
    assert (est["status"], est["cost_usd"], est["vendor"]) == ("not_tracked", None, "fake")


def test_estimate_uses_configured_write_model(db_conn: psycopg.Connection[Any]) -> None:
    """An OpenRouter `llm` with its own write model prices from that model's rows."""
    bed = _bed(db_conn)
    ws_id = bed["workspace_id"]
    db.upsert_workspace_integration(
        db_conn,
        workspace_id=ws_id,
        port="llm",
        plugin="openrouter",
        settings={"models_by_stage": {"write": "x/model-a"}},
        secrets=None,
        updated_by=bed["user_id"],
    )
    _paid_row(db_conn, ws_id, model="x/model-a", cost="0.002000")
    _paid_row(db_conn, ws_id, cost="1.000000")
    db_conn.commit()

    est = _preview(db_conn, bed, kind="improve")["estimate"]

    assert (est["model"], est["calls"]) == ("x/model-a", 1)
    rate = Decimal("0.000001")
    expected = (Decimal(est["tokens_in"] + est["tokens_out"]) * rate).quantize(Decimal("0.000001"))
    assert est["cost_usd"] == str(expected)


def _login(client: TestClient, email: str) -> dict[str, str]:
    resp = client.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD})
    assert resp.status_code == 200
    return {"X-CSRF-Token": resp.cookies["macy_csrf"]}


def _side_effect_counts(conn: psycopg.Connection[Any], ws_id: uuid.UUID) -> tuple[int, ...]:
    """Rows a preview must never add: spend, events and draft revisions."""
    with conn.cursor() as cur:
        counts = []
        for table in ("usage_ledger", "events", "drafts"):
            cur.execute(
                f"SELECT count(*) FROM {table} WHERE workspace_id = %s",  # noqa: S608 - fixed names
                (ws_id,),
            )
            row = cur.fetchone()
            assert row is not None
            counts.append(int(row[0]))
    return tuple(counts)


def test_viewer_preview_only(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    """A viewer may preview and copy the prompt but may not accept it as an edit."""
    from engine.api.app import create_api_app

    bed = _bed(db_conn)
    ws_id, draft_id = str(bed["workspace_id"]), bed["draft_id"]
    url = f"/api/v1/drafts/{draft_id}/ai-actions/preview"
    body = {
        "workspace_id": ws_id,
        "kind": "change_request",
        "instructions": "shorter intro",
        "passage": {"text": "intro"},
    }
    monkeypatch.setenv("APP_ENV", "development")

    before = _side_effect_counts(db_conn, bed["workspace_id"])
    with TestClient(create_api_app()) as client:
        hdrs = _login(client, bed["viewer"]["email"])
        preview = client.post(url, headers=hdrs, json=body)
        after_preview = _side_effect_counts(db_conn, bed["workspace_id"])
        accept = client.patch(
            f"/api/v1/drafts/{draft_id}",
            headers=hdrs,
            json={"workspace_id": ws_id, "body_md": "AI text"},
        )
        no_csrf = client.post(url, json=body)
        bad_kind = client.post(url, headers=hdrs, json={**body, "kind": "revise_brief"})
        foreign = client.post(
            f"/api/v1/drafts/{uuid.uuid4()}/ai-actions/preview", headers=hdrs, json=body
        )

    assert preview.status_code == 200
    assert after_preview == before
    out = preview.json()
    assert out["input"]["passage"] == {"text": "intro", "occurrence": 0}
    assert out["prompt_text"].endswith(json.dumps(out["input"], ensure_ascii=False))
    assert out["estimate"]["status"] == "unknown"
    assert accept.status_code == 403
    assert accept.json()["code"] == "PERMISSION_DENIED"
    assert no_csrf.status_code == 403
    assert bad_kind.status_code == 422
    assert foreign.status_code == 404
    row = db.get_draft(db_conn, workspace_id=bed["workspace_id"], draft_id=draft_id)
    assert row is not None
    assert row["payload"]["body_md"] != "AI text"


def test_non_member_cannot_preview(db_conn: psycopg.Connection[Any]) -> None:
    """A user outside the workspace is refused before any work."""
    bed = _bed(db_conn)
    outsider = db.create_or_get_user(db_conn, email=f"out-{uuid.uuid4().hex[:6]}@example.com")
    with pytest.raises(PermissionError):
        services.build_ai_action(
            db_conn,
            workspace_id=bed["workspace_id"],
            draft_id=bed["draft_id"],
            user_id=outsider["user_id"],
            kind="improve",
        )


def test_rewrite_prompt_documents_new_modes() -> None:
    """`apply_findings` and `change_request` are rewrite modes the template explains."""
    template, _ = rewrite.get_rewrite_prompt_and_version()
    for mode in ("apply_findings", "change_request"):
        assert mode in rewrite.SUPPORTED_REWRITE_MODES
        assert f"`{mode}`" in template
    for key in ("findings", "instructions", "passage", "brand_rules", "brief_summary"):
        assert f"`{key}`" in template


def test_rewrite_input_extra_cannot_replace_core_keys() -> None:
    """`extra` adds inputs; it never replaces the draft, mode, locale or brief."""
    draft = {"title": "T", "body_md": "B", "claims": []}
    for key in ("draft", "rewrite_mode", "locale", "brief"):
        with pytest.raises(ValueError, match=key):
            rewrite.build_rewrite_input(
                draft, mode="improve", primary_keyword=None, locale="pt-BR", extra={key: "x"}
            )
