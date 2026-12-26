"""M18-06 S4: integrated Send to AI returns a proposal within the monthly cap (ADR-047)."""

from __future__ import annotations

import contextlib
import hashlib
import json
import uuid
from decimal import Decimal
from typing import Any

import psycopg
import pytest
from starlette.testclient import TestClient

from engine import budget, db, services
from engine.contracts import ContentDraft
from engine.integrations.fakes import FakeLLM
from tests.test_m18_06_ai_actions import _bed, _login, _paid_row, _preview

PROPOSED_BODY = "# Proposta\n\nTexto reescrito pela IA."
FIX: dict[str, Any] = {"kind": "apply_findings", "findings": [{"source": "quality", "index": 0}]}


class _ProposingLLM(FakeLLM):
    """Returns the input draft with a new body, and keeps the input it was sent."""

    def __init__(self) -> None:
        super().__init__()
        self.inputs: list[dict[str, Any]] = []

    def complete(self, prompt: str, schema: type[Any] | None = None) -> dict[str, Any]:
        payload = json.loads(prompt.split("\n\nInput:\n", 1)[1])
        self.inputs.append(payload)
        return {**payload["draft"], "body_md": PROPOSED_BODY}


class _NoCallLLM(FakeLLM):
    def complete(self, prompt: str, schema: type[Any] | None = None) -> dict[str, Any]:
        raise AssertionError("the LLM must not be called")


def _run(conn: psycopg.Connection[Any], bed: dict[str, Any], **kwargs: Any) -> dict[str, Any]:
    params = {**FIX, "target": "integrated", **kwargs}
    return services.run_ai_action(
        conn,
        workspace_id=bed["workspace_id"],
        draft_id=bed["draft_id"],
        user_id=bed["editor"]["user_id"],
        **params,
    )


def _leave_this_month(conn: psycopg.Connection[Any], ws_id: uuid.UUID, left: Decimal) -> None:
    """Spend up to `left` under the US$ 100 cap on another stage, so the write rate stays."""
    spent = db.get_monthly_spend(conn, workspace_id=ws_id)
    db.record_usage(
        conn,
        workspace_id=ws_id,
        stage="research",
        kind="llm",
        vendor="openrouter",
        cost_usd=Decimal("100.00") - spent - left,
    )
    conn.commit()


def _ledger_rows(conn: psycopg.Connection[Any], ws_id: uuid.UUID) -> int:
    with conn.cursor() as cur:
        cur.execute("SELECT count(*) FROM usage_ledger WHERE workspace_id = %s", (ws_id,))
        row = cur.fetchone()
    assert row is not None
    return int(row[0])


def _draft_rows(conn: psycopg.Connection[Any], ws_id: uuid.UUID) -> list[tuple[Any, ...]]:
    with conn.cursor() as cur:
        cur.execute(
            "SELECT id, revision, status, payload->>'body_md' FROM drafts"
            " WHERE workspace_id = %s ORDER BY revision",
            (ws_id,),
        )
        return cur.fetchall()


def test_proposal_creates_no_revision(db_conn: psycopg.Connection[Any]) -> None:
    """The run returns a proposal, records a ledger row, and leaves the draft as it was."""
    bed = _bed(db_conn)
    ws_id = bed["workspace_id"]
    before_drafts = _draft_rows(db_conn, ws_id)
    before_ledger = _ledger_rows(db_conn, ws_id)
    fake = _ProposingLLM()

    out = _run(db_conn, bed, confirm_unknown_cost=True, llm_adapter=fake)

    assert (out["kind"], out["target"]) == ("apply_findings", "integrated")
    assert out["proposal"]["body_md"] == PROPOSED_BODY
    assert set(out["proposal"]) == {"title", "meta_description", "body_md"}
    saved = db.get_draft(db_conn, workspace_id=ws_id, draft_id=bed["draft_id"])
    assert saved is not None
    body = str(saved["payload"]["body_md"])
    assert out["base_body_sha256"] == hashlib.sha256(body.encode("utf-8")).hexdigest()
    assert _draft_rows(db_conn, ws_id) == before_drafts
    assert _ledger_rows(db_conn, ws_id) == before_ledger + 1
    assert fake.inputs[0]["findings"][0]["criterion"] == "clarity_and_structure"


def test_proposal_uses_saved_body(db_conn: psycopg.Connection[Any]) -> None:
    """A manual edit saved before the run is the body the AI reads; nothing else changes."""
    bed = _bed(db_conn)
    ws_id = bed["workspace_id"]
    edited = "# Editado à mão\n\nUm parágrafo que o editor salvou."
    services.edit_draft(
        db_conn,
        workspace_id=ws_id,
        draft_id=bed["draft_id"],
        user_id=bed["editor"]["user_id"],
        changes={"body_md": edited},
    )
    before = _draft_rows(db_conn, ws_id)
    fake = _ProposingLLM()

    _run(db_conn, bed, confirm_unknown_cost=True, llm_adapter=fake)

    assert fake.inputs[0]["draft"]["body_md"] == edited
    assert _draft_rows(db_conn, ws_id) == before


def test_projected_check_blocks_near_cap(db_conn: psycopg.Connection[Any]) -> None:
    """Month spend + 1.5 x estimate at the cap refuses before any call and writes no row."""
    bed = _bed(db_conn)
    ws_id = bed["workspace_id"]
    _paid_row(db_conn, ws_id)
    db_conn.commit()
    estimate = Decimal(_preview(db_conn, bed, **FIX)["estimate"]["cost_usd"])
    assert estimate > 0
    # Left this month: 1.4 x the estimate, under the 1.5 x projection.
    _leave_this_month(db_conn, ws_id, estimate * Decimal("1.4"))
    assert Decimal(_preview(db_conn, bed, **FIX)["estimate"]["cost_usd"]) == estimate
    rows = _ledger_rows(db_conn, ws_id)

    with pytest.raises(budget.MonthlyCapReached):
        _run(db_conn, bed, llm_adapter=_NoCallLLM())

    assert _ledger_rows(db_conn, ws_id) == rows


def test_projected_check_passes_with_room(db_conn: psycopg.Connection[Any]) -> None:
    """With 1.6 x the estimate left, the run goes ahead and is recorded."""
    bed = _bed(db_conn)
    ws_id = bed["workspace_id"]
    _paid_row(db_conn, ws_id)
    db_conn.commit()
    estimate = Decimal(_preview(db_conn, bed, **FIX)["estimate"]["cost_usd"])
    _leave_this_month(db_conn, ws_id, estimate * Decimal("1.6"))
    assert Decimal(_preview(db_conn, bed, **FIX)["estimate"]["cost_usd"]) == estimate

    out = _run(db_conn, bed, llm_adapter=_ProposingLLM())

    assert out["proposal"]["body_md"] == PROPOSED_BODY
    assert out["estimate"]["status"] == "estimated"


def test_unknown_estimate_needs_confirm_to_run(db_conn: psycopg.Connection[Any]) -> None:
    """`unknown` and `not_tracked` run only with confirm_unknown_cost; no row before that."""
    bed = _bed(db_conn)
    ws_id = bed["workspace_id"]
    rows = _ledger_rows(db_conn, ws_id)

    with pytest.raises(ValueError, match="confirm_unknown_cost"):
        _run(db_conn, bed, llm_adapter=_NoCallLLM())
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
    with pytest.raises(ValueError, match="confirm_unknown_cost"):
        _run(db_conn, bed, llm_adapter=_NoCallLLM())
    assert _ledger_rows(db_conn, ws_id) == rows

    out = _run(db_conn, bed, confirm_unknown_cost=True, llm_adapter=_ProposingLLM())
    assert out["estimate"]["status"] == "not_tracked"


@pytest.mark.parametrize("status", ["approved", "evaluating", "published", "declined"])
def test_run_refuses_non_editable_draft(db_conn: psycopg.Connection[Any], status: str) -> None:
    """A decided or in-flight draft is refused before any LLM call; no ledger row."""
    bed = _bed(db_conn)
    ws_id = bed["workspace_id"]
    row = db.get_draft(db_conn, workspace_id=ws_id, draft_id=bed["draft_id"])
    assert row is not None
    db.transition_draft_status(
        db_conn,
        workspace_id=ws_id,
        draft_id=bed["draft_id"],
        expected_statuses=(row["status"],),
        new_status=status,
    )
    rows = _ledger_rows(db_conn, ws_id)

    with pytest.raises(ValueError, match="cannot be changed"):
        _run(db_conn, bed, confirm_unknown_cost=True, llm_adapter=_NoCallLLM())

    assert _ledger_rows(db_conn, ws_id) == rows


def test_run_refuses_an_older_revision(db_conn: psycopg.Connection[Any]) -> None:
    """#205: an older revision stays editable by status, but Accept could never save it."""
    bed = _bed(db_conn)
    ws_id = bed["workspace_id"]
    row = db.get_draft(db_conn, workspace_id=ws_id, draft_id=bed["draft_id"])
    assert row is not None
    db.create_next_draft_revision(
        db_conn,
        workspace_id=ws_id,
        brief_id=row["brief_id"],
        prompt_version=row["prompt_version"],
        schema_version=row["schema_version"],
        payload=row["payload"],
        claims=[],
        status="revision",
        revision=row["revision"] + 1,
    )
    rows = _ledger_rows(db_conn, ws_id)

    with pytest.raises(ValueError, match="not the latest revision"):
        _run(db_conn, bed, confirm_unknown_cost=True, llm_adapter=_NoCallLLM())

    assert _ledger_rows(db_conn, ws_id) == rows


def test_save_race_after_the_read_is_a_conflict(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    """#205: a body saved between the read and the guarded UPDATE gives DraftChanged (409)."""
    bed = _bed(db_conn)
    ws_id, draft_id = bed["workspace_id"], bed["draft_id"]
    row = db.get_draft(db_conn, workspace_id=ws_id, draft_id=draft_id)
    assert row is not None
    base_sha = hashlib.sha256(str(row["payload"]["body_md"]).encode("utf-8")).hexdigest()
    other = "# Outro editor\n\nSalvou durante o Aceitar."
    read_draft = db.get_draft

    def read_then_other_save(conn: psycopg.Connection[Any], **kwargs: Any) -> Any:
        current = read_draft(conn, **kwargs)
        conn.execute(
            "UPDATE drafts SET payload = payload || jsonb_build_object('body_md', %s::text)"
            " WHERE workspace_id = %s AND id = %s",
            (other, ws_id, draft_id),
        )
        return current

    monkeypatch.setattr(db, "get_draft", read_then_other_save)
    with pytest.raises(Exception) as raised:  # noqa: PT011 - the type is the assertion below
        services.edit_draft(
            db_conn,
            workspace_id=ws_id,
            draft_id=draft_id,
            user_id=bed["editor"]["user_id"],
            changes={"body_md": PROPOSED_BODY},
            expected_body_sha256=base_sha,
        )
    monkeypatch.undo()

    assert type(raised.value) is services.DraftChanged
    saved = db.get_draft(db_conn, workspace_id=ws_id, draft_id=draft_id)
    assert saved is not None
    assert saved["payload"]["body_md"] == row["payload"]["body_md"]  # nothing was written


@pytest.mark.parametrize("target", ["chat", "elsewhere"])
def test_run_needs_a_server_target(db_conn: psycopg.Connection[Any], target: str) -> None:
    """The integrated and local targets run here; chat runs in the member's chat app."""
    bed = _bed(db_conn)
    with pytest.raises(ValueError, match="integrated"):
        _run(db_conn, bed, target=target, confirm_unknown_cost=True, llm_adapter=_NoCallLLM())


def test_run_of_unknown_draft_is_not_found(db_conn: psycopg.Connection[Any]) -> None:
    """A draft id the workspace does not hold is not found, before any call."""
    bed = _bed(db_conn)
    with pytest.raises(LookupError):
        _run(
            db_conn,
            {**bed, "draft_id": uuid.uuid4()},
            confirm_unknown_cost=True,
            llm_adapter=_NoCallLLM(),
        )


@pytest.mark.parametrize(
    "ai_action",
    [{"kind": "rewrite_everything", "target": "chat"}, {"kind": "improve", "target": "elsewhere"}],
)
def test_edit_refuses_unknown_ai_action(
    db_conn: psycopg.Connection[Any], ai_action: dict[str, str]
) -> None:
    """The service checks ai_action too, so CLI and MCP callers cannot record any value."""
    bed = _bed(db_conn)
    with pytest.raises(ValueError, match="ai_action"):
        services.edit_draft(
            db_conn,
            workspace_id=bed["workspace_id"],
            draft_id=bed["draft_id"],
            user_id=bed["editor"]["user_id"],
            changes={"title": "Outro"},
            ai_action=ai_action,
        )


def test_viewer_cannot_run(db_conn: psycopg.Connection[Any]) -> None:
    """A viewer may preview but not run: the run spends."""
    bed = _bed(db_conn)
    with pytest.raises(PermissionError):
        services.run_ai_action(
            db_conn,
            workspace_id=bed["workspace_id"],
            draft_id=bed["draft_id"],
            user_id=bed["viewer"]["user_id"],
            target="integrated",
            confirm_unknown_cost=True,
            llm_adapter=_NoCallLLM(),
            **FIX,
        )


def _run_body(ws_id: str) -> dict[str, Any]:
    return {"workspace_id": ws_id, **FIX, "target": "integrated", "confirm_unknown_cost": True}


def _route_bed(conn: psycopg.Connection[Any]) -> dict[str, Any]:
    bed = _bed(conn)
    db.upsert_workspace_integration(
        conn,
        workspace_id=bed["workspace_id"],
        port="llm",
        plugin="fake",
        settings={},
        secrets=None,
        updated_by=bed["user_id"],
    )
    conn.commit()
    return bed


def test_accept_refuses_changed_body(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Another editor saves after the run: Accept gets 409 DRAFT_CHANGED and their edit stays."""
    from engine.api.app import create_api_app

    bed = _route_bed(db_conn)
    ws_id, draft_id = str(bed["workspace_id"]), bed["draft_id"]
    monkeypatch.setenv("APP_ENV", "development")
    other = "# Outro editor\n\nSalvou antes do Aceitar."

    with TestClient(create_api_app()) as client:
        hdrs = _login(client, bed["editor"]["email"])
        ran = client.post(
            f"/api/v1/drafts/{draft_id}/ai-actions",
            headers=hdrs,
            json=_run_body(ws_id),
        )
        assert ran.status_code == 200
        out = ran.json()
        services.edit_draft(
            db_conn,
            workspace_id=bed["workspace_id"],
            draft_id=draft_id,
            user_id=bed["user_id"],
            changes={"body_md": other},
        )
        db_conn.commit()
        accept = client.patch(
            f"/api/v1/drafts/{draft_id}",
            headers=hdrs,
            json={
                "workspace_id": ws_id,
                "body_md": out["proposal"]["body_md"],
                "base_body_sha256": out["base_body_sha256"],
                "ai_action": {"kind": "apply_findings", "target": "integrated"},
            },
        )

    assert accept.status_code == 409
    assert accept.json()["code"] == "DRAFT_CHANGED"
    assert accept.json()["recovery_hint"]
    row = db.get_draft(db_conn, workspace_id=bed["workspace_id"], draft_id=draft_id)
    assert row is not None
    assert row["payload"]["body_md"] == other


def test_accept_records_ai_action(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Accept saves through PATCH; draft.edited carries ai_action and the actor, no proposal_id."""
    from engine.api.app import create_api_app

    bed = _route_bed(db_conn)
    ws_id, draft_id = str(bed["workspace_id"]), bed["draft_id"]
    revision = _draft_rows(db_conn, bed["workspace_id"])[0][1]
    monkeypatch.setenv("APP_ENV", "development")

    with TestClient(create_api_app()) as client:
        hdrs = _login(client, bed["editor"]["email"])
        out = client.post(
            f"/api/v1/drafts/{draft_id}/ai-actions",
            headers=hdrs,
            json=_run_body(ws_id),
        ).json()
        accept = client.patch(
            f"/api/v1/drafts/{draft_id}",
            headers=hdrs,
            json={
                "workspace_id": ws_id,
                "body_md": "# Aceito\n\nTexto da proposta.",
                "base_body_sha256": out["base_body_sha256"],
                "ai_action": {"kind": "apply_findings", "target": "integrated"},
            },
        )
        bad_target = client.patch(
            f"/api/v1/drafts/{draft_id}",
            headers=hdrs,
            json={
                "workspace_id": ws_id,
                "title": "X",
                "ai_action": {"kind": "apply_findings", "target": "elsewhere"},
            },
        )

    assert accept.status_code == 200
    assert (accept.json()["draft"]["status"], accept.json()["draft"]["revision"]) == (
        "draft",
        revision,
    )
    assert bad_target.status_code == 422
    event = db.list_events(db_conn, workspace_id=bed["workspace_id"], event_type="draft.edited")[0]
    assert event["actor_user_id"] == bed["editor"]["user_id"]
    assert event["payload"]["fields"] == ["body_md"]
    assert event["payload"]["ai_action"] == {
        "kind": "apply_findings",
        "target": "integrated",
        "unverified": True,
    }
    assert "proposal_id" not in event["payload"]


def test_run_route_returns_proposal(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    """The route needs CSRF, refuses an unconfirmed untracked cost and returns the proposal."""
    from engine.api.app import create_api_app

    bed = _route_bed(db_conn)
    ws_id, draft_id = str(bed["workspace_id"]), bed["draft_id"]
    url = f"/api/v1/drafts/{draft_id}/ai-actions"
    body = {"workspace_id": ws_id, **FIX, "target": "integrated"}
    monkeypatch.setenv("APP_ENV", "development")
    before = _draft_rows(db_conn, bed["workspace_id"])

    with TestClient(create_api_app()) as client:
        hdrs = _login(client, bed["editor"]["email"])
        no_csrf = client.post(url, json={**body, "confirm_unknown_cost": True})
        unconfirmed = client.post(url, headers=hdrs, json=body)
        brief_kind = client.post(url, headers=hdrs, json={**body, "kind": "revise_brief"})
        chat = client.post(url, headers=hdrs, json={**body, "target": "chat"})
        ran = client.post(url, headers=hdrs, json={**body, "confirm_unknown_cost": True})

    assert no_csrf.status_code == 403
    assert unconfirmed.status_code == 400
    assert "confirm_unknown_cost" in unconfirmed.json()["user_message"]
    assert (brief_kind.status_code, chat.status_code) == (422, 422)
    assert ran.status_code == 200
    assert ran.json()["proposal"]["body_md"]
    assert _draft_rows(db_conn, bed["workspace_id"]) == before


class _OtherClaimLLM(_ProposingLLM):
    """An answer with a good text and claims that Macy does not keep."""

    def __init__(self) -> None:
        super().__init__()
        self.schemas: list[dict[str, Any]] = []

    def complete(self, prompt: str, schema: type[Any] | None = None) -> dict[str, Any]:
        assert schema is not None
        self.schemas.append(schema.model_json_schema())
        claims = [{"text": "a", "kind": "opinion"}, {"text": "b", "kind": "fact"}]
        return {**super().complete(prompt, schema), "claims": claims}


def test_claims_that_are_not_kept_do_not_fail_a_paid_answer(
    db_conn: psycopg.Connection[Any],
) -> None:
    bed = _bed(db_conn)
    adapter = _OtherClaimLLM()
    before = _ledger_rows(db_conn, bed["workspace_id"])
    body = ""
    try:
        answer = _run(db_conn, bed, llm_adapter=adapter, confirm_unknown_cost=True)
        body = answer["proposal"]["body_md"]
    except ValueError as exc:
        body = str(exc)
    assert body == PROPOSED_BODY
    assert len(adapter.schemas) == 1
    assert _ledger_rows(db_conn, bed["workspace_id"]) == before + 1


def test_the_model_gets_the_same_answer_schema_as_before(
    db_conn: psycopg.Connection[Any],
) -> None:
    adapter = _OtherClaimLLM()
    with contextlib.suppress(ValueError):
        _run(db_conn, _bed(db_conn), llm_adapter=adapter, confirm_unknown_cost=True)
    assert adapter.schemas[0] == ContentDraft.model_json_schema()
    kind = ContentDraft.model_json_schema()["$defs"]["DraftClaim"]["properties"]["kind"]
    assert kind == {"default": "analysis", "title": "Kind", "type": "string"}
