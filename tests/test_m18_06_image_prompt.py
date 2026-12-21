"""M18-06 S8c (#211): Send to AI `image_prompt` kind for one image slot (ADR-047, ADR-048)."""

from __future__ import annotations

import hashlib
import json
import os
import re
import socket
import uuid
from decimal import Decimal
from typing import Any

import psycopg
import pytest
from psycopg.types.json import Jsonb
from starlette.testclient import TestClient

from engine import budget, db, services
from engine.integrations.fakes import FakeLLM
from engine.integrations.openai_compat import OllamaLLM
from engine.mcp.server import create_mcp_server
from tests.test_llm_cost_and_key_scope import _fake_dns
from tests.test_m18_06_ai_actions import _bed, _login, _paid_row
from tests.test_mcp_research_gate1 import _call_mcp_tool

NEW_PROMPT = "Flat illustration of a bar chart that rises left to right, brand teal"
BODY = (
    "# Título\n\nAbertura do texto.\n\nO gráfico mostra a alta das vendas.\n\n"
    "<!-- macy:image chart -->\n\nDepois do gráfico vem a conclusão.\n\nFim."
)
SLOTS = [
    {"id": "hero", "purpose": "hero", "prompt": "P hero", "alt_text": "A hero"},
    {
        "id": "chart",
        "purpose": "inline",
        "prompt": "P chart",
        "alt_text": "A chart",
        "aspect_ratio": "4:3",
        "style_notes": "flat",
    },
]
IMG: dict[str, Any] = {"kind": "image_prompt", "slot_id": "chart"}
LAN_URL = "http://192.168.1.20:11434/v1"


class _PromptLLM(FakeLLM):
    """Answers with a new image prompt and keeps the input it was sent."""

    def __init__(self) -> None:
        super().__init__()
        self.inputs: list[dict[str, Any]] = []

    def complete(self, prompt: str, schema: type[Any] | None = None) -> dict[str, Any]:
        payload = json.loads(prompt.split("\n\nInput:\n", 1)[1])
        self.inputs.append(payload)
        return {**payload.get("draft", {}), "prompt": NEW_PROMPT}


class _NoCallLLM(FakeLLM):
    def complete(self, prompt: str, schema: type[Any] | None = None) -> dict[str, Any]:
        raise AssertionError("the LLM must not be called")


def _slot_bed(conn: psycopg.Connection[Any], status: str = "pass") -> dict[str, Any]:
    bed = _bed(conn)
    conn.execute(
        "UPDATE drafts SET status = %s,"
        " payload = payload || %s WHERE workspace_id = %s AND id = %s",
        (
            status,
            Jsonb({"image_slots": SLOTS, "body_md": BODY}),
            bed["workspace_id"],
            bed["draft_id"],
        ),
    )
    conn.commit()
    return bed


def _preview(conn: psycopg.Connection[Any], bed: dict[str, Any], **kw: Any) -> dict[str, Any]:
    return services.build_ai_action(
        conn,
        workspace_id=bed["workspace_id"],
        draft_id=bed["draft_id"],
        user_id=bed["editor"]["user_id"],
        **{**IMG, **kw},
    )


def _run(
    conn: psycopg.Connection[Any], bed: dict[str, Any], who: str = "editor", **kw: Any
) -> dict[str, Any]:
    return services.run_ai_action(
        conn,
        workspace_id=bed["workspace_id"],
        draft_id=bed["draft_id"],
        user_id=bed[who]["user_id"],
        **{**IMG, "target": "integrated", **kw},
    )


def _ledger(conn: psycopg.Connection[Any], ws_id: uuid.UUID) -> list[tuple[str, str | None]]:
    with conn.cursor() as cur:
        cur.execute(
            "SELECT stage, prompt_version FROM usage_ledger WHERE workspace_id = %s ORDER BY id",
            (ws_id,),
        )
        return [(str(s), v) for s, v in cur.fetchall()]


def _payload(conn: psycopg.Connection[Any], bed: dict[str, Any]) -> dict[str, Any]:
    row = db.get_draft(conn, workspace_id=bed["workspace_id"], draft_id=bed["draft_id"])
    assert row is not None
    return dict(row["payload"])


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def test_image_prompt_preview_assembles_the_slot(db_conn: psycopg.Connection[Any]) -> None:
    """The preview reads one slot and the passage at its marker; the draft stays as it was."""
    bed = _slot_bed(db_conn)
    before = _payload(db_conn, bed)

    out = _preview(db_conn, bed, instructions="Use the brand teal.")

    assert (out["kind"], out["template_id"], out.get("slot_id")) == (
        "image_prompt",
        "image_prompt",
        "chart",
    )
    assert re.fullmatch(r"image_prompt\.md:[0-9a-f]{16}", out["prompt_version"])
    assert out["input"]["slot"] == {
        "id": "chart",
        "purpose": "inline",
        "prompt": "P chart",
        "alt_text": "A chart",
        "aspect_ratio": "4:3",
        "style_notes": "flat",
    }
    assert out["input"]["passage"] == (
        "O gráfico mostra a alta das vendas.\n\nDepois do gráfico vem a conclusão."
    )
    assert out["input"]["draft_title"] == before["title"]
    assert out["input"]["instructions"] == "Use the brand teal."
    assert set(out["output_schema"]["properties"]) == {"prompt"}
    assert out["base_body_sha256"] == _sha("P chart")
    assert out["estimate"]["status"] in {"unknown", "not_tracked"}
    hero = _preview(db_conn, bed, slot_id="hero")
    assert hero["input"]["passage"] == BODY
    assert _payload(db_conn, bed) == before


def test_image_prompt_needs_a_known_slot(db_conn: psycopg.Connection[Any]) -> None:
    bed = _slot_bed(db_conn)
    with pytest.raises(ValueError, match="slot_id"):
        _preview(db_conn, bed, slot_id=None)
    with pytest.raises(LookupError, match="Image slot 'nope' not found"):
        _preview(db_conn, bed, slot_id="nope")
    with pytest.raises(ValueError, match="slot_id"):
        _preview(db_conn, bed, kind="improve")


def test_image_prompt_run_returns_a_prompt_and_writes_one_ledger_row(
    db_conn: psycopg.Connection[Any],
) -> None:
    """Integrated run: one `write` ledger row tagged with the image prompt version; no edit."""
    bed = _slot_bed(db_conn)
    ws_id = bed["workspace_id"]
    before, rows = _payload(db_conn, bed), _ledger(db_conn, ws_id)
    fake = _PromptLLM()

    out = _run(db_conn, bed, confirm_unknown_cost=True, llm_adapter=fake)

    assert (out["kind"], out["target"], out.get("slot_id")) == (
        "image_prompt",
        "integrated",
        "chart",
    )
    assert out["proposal"] == {"prompt": NEW_PROMPT}
    assert out["base_body_sha256"] == _sha("P chart")
    assert fake.inputs[0]["slot"]["id"] == "chart"
    version = _preview(db_conn, bed)["prompt_version"]
    assert _ledger(db_conn, ws_id) == [*rows, ("write", version)]
    assert _payload(db_conn, bed) == before


def test_image_prompt_run_checks_the_cap_before_the_call(db_conn: psycopg.Connection[Any]) -> None:
    """Unknown cost needs confirmation; month spend + 1.5 x estimate over the cap refuses."""
    bed = _slot_bed(db_conn)
    ws_id = bed["workspace_id"]
    rows = _ledger(db_conn, ws_id)
    with pytest.raises(ValueError, match="confirm_unknown_cost"):
        _run(db_conn, bed, llm_adapter=_NoCallLLM())
    _paid_row(db_conn, ws_id)
    db_conn.commit()
    estimate = Decimal(_preview(db_conn, bed)["estimate"]["cost_usd"])
    assert estimate > 0
    db.record_usage(
        db_conn,
        workspace_id=ws_id,
        stage="research",
        kind="llm",
        vendor="openrouter",
        cost_usd=Decimal("100.00")
        - db.get_monthly_spend(db_conn, workspace_id=ws_id)
        - estimate * Decimal("1.4"),
    )
    db_conn.commit()
    rows = _ledger(db_conn, ws_id)

    with pytest.raises(budget.MonthlyCapReached):
        _run(db_conn, bed, llm_adapter=_NoCallLLM())

    assert _ledger(db_conn, ws_id) == rows


def test_image_prompt_local_run_writes_a_free_ledger_row(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(socket, "getaddrinfo", _fake_dns({"ollama.lan": ["10.0.0.7"]}))
    bed = _slot_bed(db_conn)
    services.save_integration(
        db_conn,
        workspace_id=bed["workspace_id"],
        user_id=bed["user_id"],
        port="llm_local",
        plugin="ollama",
        settings={"base_url": LAN_URL, "free_local": True},
    )
    fake = _PromptLLM()
    monkeypatch.setattr(
        OllamaLLM, "complete", lambda _s, prompt, schema=None, **_k: fake.complete(prompt)
    )
    rows = _ledger(db_conn, bed["workspace_id"])

    out = _run(db_conn, bed, target="local")

    assert (out["proposal"], Decimal(out["estimate"]["cost_usd"])) == (
        {"prompt": NEW_PROMPT},
        Decimal(0),
    )
    version = _preview(db_conn, bed)["prompt_version"]
    assert _ledger(db_conn, bed["workspace_id"]) == [*rows, ("write", version)]


def test_image_prompt_deny_cases(db_conn: psycopg.Connection[Any]) -> None:
    """Viewer, another workspace and an approved draft: refused before any call or row."""
    bed = _slot_bed(db_conn)
    other = _slot_bed(db_conn)
    rows = _ledger(db_conn, bed["workspace_id"])
    with pytest.raises(PermissionError):
        _run(db_conn, bed, who="viewer", confirm_unknown_cost=True, llm_adapter=_NoCallLLM())
    with pytest.raises(LookupError):
        services.run_ai_action(
            db_conn,
            workspace_id=bed["workspace_id"],
            draft_id=other["draft_id"],
            user_id=bed["editor"]["user_id"],
            target="integrated",
            confirm_unknown_cost=True,
            llm_adapter=_NoCallLLM(),
            **IMG,
        )
    approved = _slot_bed(db_conn, "approved")
    with pytest.raises(ValueError, match="cannot be changed by an AI action"):
        _run(db_conn, approved, confirm_unknown_cost=True, llm_adapter=_NoCallLLM())
    assert _ledger(db_conn, bed["workspace_id"]) == rows


def _propose(conn: psycopg.Connection[Any], bed: dict[str, Any], **over: Any) -> dict[str, Any]:
    current = db.get_draft(conn, workspace_id=bed["workspace_id"], draft_id=bed["draft_id"])
    assert current is not None
    args: dict[str, Any] = {
        "base_revision": current["revision"],
        "base_body_sha256": _sha("P chart"),
        "body_md": NEW_PROMPT,
        "kind": "image_prompt",
        "slot_id": "chart",
        **over,
    }
    return services.propose_draft_edit(
        conn,
        workspace_id=bed["workspace_id"],
        draft_id=bed["draft_id"],
        user_id=bed["editor"]["user_id"],
        **args,
    )


def test_image_prompt_proposal_is_accepted_as_a_slot_edit(
    db_conn: psycopg.Connection[Any],
) -> None:
    """The inbox accepts an `image_prompt` proposal through `update_image_slot` only."""
    bed = _slot_bed(db_conn)
    row = _propose(db_conn, bed)
    assert (row.get("kind"), row.get("slot_id"), row["stale"]) == ("image_prompt", "chart", False)

    out = services.accept_ai_proposal(
        db_conn,
        workspace_id=bed["workspace_id"],
        draft_id=bed["draft_id"],
        user_id=bed["editor"]["user_id"],
        proposal_id=row["id"],
    )

    assert out["status"] == "draft"
    assert out["payload"]["image_slots"][1]["prompt"] == NEW_PROMPT
    assert out["payload"]["body_md"] == BODY
    events = db.list_events(db_conn, workspace_id=bed["workspace_id"], event_type="draft.edited")
    assert events[0]["payload"]["slot_id"] == "chart"
    assert events[0]["payload"]["fields"] == ["prompt"]
    assert events[0]["payload"]["proposal_id"] == str(row["id"])
    assert events[0]["actor_user_id"] == bed["editor"]["user_id"]


def test_image_prompt_proposal_input_rules(db_conn: psycopg.Connection[Any]) -> None:
    bed = _slot_bed(db_conn)
    with pytest.raises(ValueError, match="slot_id"):
        _propose(db_conn, bed, slot_id=None)
    with pytest.raises(ValueError, match="slot_id"):
        _propose(db_conn, bed, kind="draft_edit")
    with pytest.raises(ValueError, match="title"):
        _propose(db_conn, bed, title="A title")
    with pytest.raises(LookupError, match="Image slot 'nope' not found"):
        _propose(db_conn, bed, slot_id="nope")
    with pytest.raises(ValueError, match="kind"):
        _propose(db_conn, bed, kind="other")
    with pytest.raises(ValueError, match="longer than 4000"):
        _propose(db_conn, bed, body_md="x" * 4_001)
    plain = _propose(db_conn, bed, kind="draft_edit", slot_id=None, body_md="# New body")
    assert (plain.get("kind"), plain.get("slot_id")) == ("draft_edit", None)


def test_image_prompt_proposal_on_approved_draft_is_refused(
    db_conn: psycopg.Connection[Any],
) -> None:
    bed = _slot_bed(db_conn)
    row = _propose(db_conn, bed)
    db_conn.execute(
        "UPDATE drafts SET status = 'approved' WHERE workspace_id = %s AND id = %s",
        (bed["workspace_id"], bed["draft_id"]),
    )
    db_conn.commit()
    with pytest.raises(ValueError, match="cannot be edited"):
        services.accept_ai_proposal(
            db_conn,
            workspace_id=bed["workspace_id"],
            draft_id=bed["draft_id"],
            user_id=bed["editor"]["user_id"],
            proposal_id=row["id"],
        )
    assert _payload(db_conn, bed)["image_slots"] == SLOTS
    pending = db.list_pending_ai_proposals(
        db_conn, workspace_id=bed["workspace_id"], draft_id=bed["draft_id"]
    )
    assert [(p["id"], p["status"]) for p in pending] == [(row["id"], "pending")]


def test_mcp_image_prompt_round_trip(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    """The MCP prompt names the slot; the tool stores an `image_prompt` proposal."""
    import asyncio

    bed = _slot_bed(db_conn)
    monkeypatch.setenv("APP_ENV", "development")
    env = {**os.environ, "MACY_USER_EMAIL": bed["editor"]["email"]}
    bundle: Any = create_mcp_server(mock=False, transport="stdio", env=env)
    ws_id, draft_id = str(bed["workspace_id"]), str(bed["draft_id"])
    preview = _preview(db_conn, bed)
    assert preview["template_id"] == "image_prompt"
    prompt = asyncio.run(
        bundle.mcp.get_prompt(
            "macy_ai_action",
            {
                "workspace_id": ws_id,
                "draft_id": draft_id,
                "kind": "image_prompt",
                "slot_id": "chart",
            },
        )
    )
    text = prompt.messages[0].content.text
    assert preview["prompt_text"] in text
    assert "kind=image_prompt" in text
    assert "slot_id=chart" in text

    out = _call_mcp_tool(
        bundle,
        "macy_propose_draft_edit",
        {
            "workspace_id": ws_id,
            "draft_id": draft_id,
            "base_revision": preview["base_revision"],
            "base_body_sha256": preview["base_body_sha256"],
            "body_md": NEW_PROMPT,
            "kind": "image_prompt",
            "slot_id": "chart",
            "actor_user_id": str(bed["editor"]["user_id"]),
        },
    )
    assert out["ok"] is True
    stored = db.list_pending_ai_proposals(
        db_conn, workspace_id=bed["workspace_id"], draft_id=bed["draft_id"]
    )
    assert [(p["kind"], p["slot_id"], p["body_md"]) for p in stored] == [
        ("image_prompt", "chart", NEW_PROMPT)
    ]
    # The Studio inbox lists slot proposals with their kind and slot (#211 S2).
    inbox = services.list_ai_proposals(
        db_conn,
        workspace_id=bed["workspace_id"],
        draft_id=bed["draft_id"],
        user_id=bed["editor"]["user_id"],
    )
    assert [(p["kind"], p["slot_id"], p["stale"]) for p in inbox] == [
        ("image_prompt", "chart", False)
    ]
    assert _payload(db_conn, bed)["image_slots"] == SLOTS


def test_rest_image_prompt_preview_and_viewer_run(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    from engine.api.app import create_api_app

    monkeypatch.setenv("APP_ENV", "development")
    bed = _slot_bed(db_conn)
    ws_id, draft_id = str(bed["workspace_id"]), str(bed["draft_id"])
    body = {"workspace_id": ws_id, **IMG}
    with TestClient(create_api_app()) as client:
        hdrs = _login(client, bed["viewer"]["email"])
        preview = client.post(
            f"/api/v1/drafts/{draft_id}/ai-actions/preview", headers=hdrs, json=body
        )
        assert preview.status_code == 200
        assert preview.json()["slot_id"] == "chart"
        run = client.post(
            f"/api/v1/drafts/{draft_id}/ai-actions",
            headers=hdrs,
            json={**body, "target": "integrated", "confirm_unknown_cost": True},
        )
        assert (run.status_code, run.json().get("code")) == (403, "PERMISSION_DENIED")


def test_body_edit_cannot_claim_image_prompt(db_conn: psycopg.Connection[Any]) -> None:
    """An `image_prompt` result is never saved as a body edit, even if the client says so."""
    bed = _slot_bed(db_conn)
    with pytest.raises(ValueError, match="update_image_slot"):
        services.edit_draft(
            db_conn,
            workspace_id=bed["workspace_id"],
            draft_id=bed["draft_id"],
            user_id=bed["editor"]["user_id"],
            changes={"body_md": NEW_PROMPT},
            ai_action={"kind": "image_prompt", "target": "integrated"},
        )
    assert _payload(db_conn, bed)["body_md"] == BODY


def _accept(conn: psycopg.Connection[Any], bed: dict[str, Any], proposal_id: Any) -> Any:
    return services.accept_ai_proposal(
        conn,
        workspace_id=bed["workspace_id"],
        draft_id=bed["draft_id"],
        user_id=bed["editor"]["user_id"],
        proposal_id=proposal_id,
    )


def test_slot_proposal_is_stale_when_the_slot_prompt_changed(
    db_conn: psycopg.Connection[Any],
) -> None:
    """A human edit of the slot prompt makes the proposal stale; a body edit does not."""
    bed = _slot_bed(db_conn)
    edited = _propose(db_conn, bed)
    services.update_image_slot(
        db_conn,
        workspace_id=bed["workspace_id"],
        draft_id=bed["draft_id"],
        user_id=bed["editor"]["user_id"],
        slot_id="chart",
        prompt="Human prompt",
    )
    with pytest.raises(services.AiProposalConflict, match="confirm"):
        _accept(db_conn, bed, edited["id"])
    assert _payload(db_conn, bed)["image_slots"][1]["prompt"] == "Human prompt"

    fresh = _propose(db_conn, bed, base_body_sha256=_sha("Human prompt"))
    services.edit_draft(
        db_conn,
        workspace_id=bed["workspace_id"],
        draft_id=bed["draft_id"],
        user_id=bed["editor"]["user_id"],
        changes={"body_md": BODY + "\n\nNovo parágrafo."},
    )
    out = _accept(db_conn, bed, fresh["id"])
    assert out["payload"]["image_slots"][1]["prompt"] == NEW_PROMPT


def test_slot_edit_records_an_unverified_ai_action(db_conn: psycopg.Connection[Any]) -> None:
    """Accepting a run result names the action in `draft.edited`; bad metadata is refused."""
    bed = _slot_bed(db_conn)

    def _set(**kw: Any) -> dict[str, Any]:
        return services.update_image_slot(
            db_conn,
            workspace_id=bed["workspace_id"],
            draft_id=bed["draft_id"],
            user_id=bed["editor"]["user_id"],
            slot_id="chart",
            **kw,
        )

    for bad, change in (
        ({"kind": "improve", "target": "integrated"}, {"prompt": NEW_PROMPT}),
        ({"kind": "image_prompt", "target": "elsewhere"}, {"prompt": NEW_PROMPT}),
        ({"kind": "image_prompt", "target": "local"}, {"alt_text": "Other alt"}),
    ):
        with pytest.raises(ValueError, match="ai_action"):
            _set(ai_action=bad, **change)
    assert _payload(db_conn, bed)["image_slots"] == SLOTS

    _set(prompt=NEW_PROMPT, ai_action={"kind": "image_prompt", "target": "local"})

    events = db.list_events(db_conn, workspace_id=bed["workspace_id"], event_type="draft.edited")
    assert events[0]["payload"]["ai_action"] == {
        "kind": "image_prompt",
        "target": "local",
        "unverified": True,
    }
    assert events[0]["actor_user_id"] == bed["editor"]["user_id"]


def test_rest_slot_put_passes_the_ai_action(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    from engine.api.app import create_api_app

    monkeypatch.setenv("APP_ENV", "development")
    bed = _slot_bed(db_conn)
    ws_id, draft_id = str(bed["workspace_id"]), str(bed["draft_id"])
    with TestClient(create_api_app()) as client:
        hdrs = _login(client, bed["editor"]["email"])
        resp = client.put(
            f"/api/v1/drafts/{draft_id}/image-slots/chart",
            headers=hdrs,
            json={
                "workspace_id": ws_id,
                "prompt": NEW_PROMPT,
                "ai_action": {"kind": "image_prompt", "target": "integrated"},
            },
        )
        assert resp.status_code == 200
        bad = client.post(
            f"/api/v1/drafts/{draft_id}/ai-actions/preview",
            headers=hdrs,
            json={"workspace_id": ws_id, **IMG, "slot_id": "Bad Slot!"},
        )
        assert bad.status_code == 422
    events = db.list_events(db_conn, workspace_id=bed["workspace_id"], event_type="draft.edited")
    assert events[0]["payload"]["ai_action"]["target"] == "integrated"


def test_run_result_accept_refuses_a_slot_prompt_saved_since(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Run, a human edits the slot prompt, then Accept with the hash the AI read: 409."""
    from engine.api.app import create_api_app

    monkeypatch.setenv("APP_ENV", "development")
    bed = _slot_bed(db_conn)
    read = _run(db_conn, bed, confirm_unknown_cost=True, llm_adapter=_PromptLLM())
    ws_id, draft_id = str(bed["workspace_id"]), str(bed["draft_id"])
    accept = {
        "workspace_id": ws_id,
        "prompt": read["proposal"]["prompt"],
        "ai_action": {"kind": "image_prompt", "target": "integrated"},
        "base_prompt_sha256": read["base_body_sha256"],
    }
    with TestClient(create_api_app()) as client:
        hdrs = _login(client, bed["editor"]["email"])
        url = f"/api/v1/drafts/{draft_id}/image-slots/chart"
        human = client.put(url, headers=hdrs, json={"workspace_id": ws_id, "prompt": "Human"})
        assert human.status_code == 200
        late = client.put(url, headers=hdrs, json=accept)
        assert (late.status_code, late.json().get("code")) == (409, "DRAFT_CHANGED")
        assert _payload(db_conn, bed)["image_slots"][1]["prompt"] == "Human"
        fresh = client.put(url, headers=hdrs, json={**accept, "base_prompt_sha256": _sha("Human")})
        assert fresh.status_code == 200
    assert _payload(db_conn, bed)["image_slots"][1]["prompt"] == NEW_PROMPT


def test_slot_passage_falls_back_to_the_body() -> None:
    """A marker with only markers around it, or no marker at all, gets the whole body."""
    from engine.production.image_prompt import slot_passage

    body = "Intro.\n\n<!-- macy:image a -->\n\n<!-- macy:image b -->"
    assert slot_passage({"id": "b", "purpose": "inline"}, body) == body
    assert slot_passage({"id": "zz", "purpose": "diagram"}, body) == body
    assert slot_passage({"id": "a", "purpose": "inline"}, body) == "Intro."
