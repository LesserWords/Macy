"""M18-06 S6 Red->Green tests: Gate 2 Decline, free quick check, re-verify claims, cost (#135)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any
from unittest.mock import patch

import psycopg
import pytest
from starlette.testclient import TestClient

from engine import db, passwords, services
from tests.test_m15_03_draft_studio_api import PASSWORD, _bed, _login


def _client(monkeypatch: pytest.MonkeyPatch) -> TestClient:
    from engine.api.app import create_api_app

    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    monkeypatch.setenv("APP_ENV", "development")
    return TestClient(create_api_app())


def _creator_email(conn: psycopg.Connection[Any], bed: dict[str, Any]) -> str:
    row = conn.execute("SELECT email FROM users WHERE id = %s", (bed["creator_id"],)).fetchone()
    assert row is not None
    db.set_user_password_hash(
        conn, user_id=bed["creator_id"], password_hash=passwords.hash_password(PASSWORD)
    )
    conn.commit()
    return str(row[0])


def make_evaluable(
    conn: psycopg.Connection[Any], draft_id: uuid.UUID, *, long_body: bool = True
) -> None:
    """The shared review bed stores `cta` as a string and a short body; give both a valid shape."""
    body = "# Varejo Optico: como capturar o avanco em lentes digitais\n\n" + "\n\n".join(
        f"## Secao {i}\n\n" + "Redes de oticas que padronizam o atendimento ampliam a margem. " * 14
        for i in range(1, 9)
    )
    cta = '{"headline": "Solicite nosso checklist operacional gratuito."}'
    conn.execute(
        "UPDATE drafts SET payload = jsonb_set(payload, '{cta}', %s::jsonb) WHERE id = %s",
        (cta, draft_id),
    )
    if long_body:
        conn.execute(
            "UPDATE drafts SET payload = jsonb_set(payload, '{body_md}', to_jsonb(%s::text))"
            " WHERE id = %s",
            (body, draft_id),
        )
    conn.commit()


def _usage(conn: psycopg.Connection[Any], ws_id: uuid.UUID, **kwargs: Any) -> None:
    db.record_usage(conn, workspace_id=ws_id, kind="llm", vendor="openrouter", **kwargs)


def _ledger_rows(conn: psycopg.Connection[Any], ws_id: uuid.UUID) -> int:
    row = conn.execute("SELECT count(*) FROM usage_ledger WHERE workspace_id = %s", (ws_id,))
    return int(row.fetchone()[0])  # type: ignore[index]


def test_decline_with_note(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    bed = _bed(db_conn, "gate2-decline")
    ws_id, draft_id = str(bed["workspace_id"]), bed["draft"]["id"]
    email = _creator_email(db_conn, bed)

    with _client(monkeypatch) as client:
        hdrs = _login(client, email)
        body = {"workspace_id": ws_id, "decision": "decline", "note": "angle is off-brand"}
        resp = client.post(f"/api/v1/drafts/{draft_id}/decide", headers=hdrs, json=body)
        assert resp.status_code == 200
        view = client.get(f"/api/v1/drafts/{draft_id}?workspace_id={ws_id}").json()

    assert view["draft"]["status"] == "declined"
    assert view["draft"].get("decision_note") == "angle is off-brand"
    events = db.list_events(db_conn, workspace_id=bed["workspace_id"], event_type="draft.decided")
    assert events[0]["payload"]["note"] == "angle is off-brand"


def test_quick_check_is_deterministic_only(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    bed = _bed(db_conn, "gate2-quick")
    ws_id, draft_id = str(bed["workspace_id"]), bed["draft"]["id"]

    with _client(monkeypatch) as client:
        hdrs = _login(client, bed["editor"]["email"])
        with patch("engine.services.evaluate_draft", return_value={"verdict": "pass"}) as ev:
            quick = {"workspace_id": ws_id, "deterministic_only": True}
            client.post(f"/api/v1/drafts/{draft_id}/check", headers=hdrs, json=quick)
            client.post(
                f"/api/v1/drafts/{draft_id}/check", headers=hdrs, json={"workspace_id": ws_id}
            )
    flags = [call.kwargs.get("deterministic_only") for call in ev.call_args_list]
    assert flags == [True, False]


def test_quick_check_makes_no_llm_call(db_conn: psycopg.Connection[Any]) -> None:
    """The free path writes no usage row: the rubric LLM is never asked."""
    bed = _bed(db_conn, "gate2-free")
    ws_id, draft_id = bed["workspace_id"], bed["draft"]["id"]
    make_evaluable(db_conn, draft_id)
    services.edit_draft(
        db_conn,
        workspace_id=ws_id,
        draft_id=draft_id,
        user_id=bed["editor"]["user_id"],
        changes={"title": "Título revisto"},
    )
    before = _ledger_rows(db_conn, ws_id)

    class _NoLLM:
        def complete(self, prompt: str, schema: Any = None) -> dict[str, Any]:
            raise AssertionError("the quick check must not call the LLM")

        def healthcheck(self) -> None:
            return None

    out = services.evaluate_draft(
        db_conn,
        workspace_id=ws_id,
        draft_id=draft_id,
        user_id=bed["editor"]["user_id"],
        llm_adapter=_NoLLM(),
        deterministic_only=True,
    )
    assert out["report"].verdict == "PASS"
    assert out["draft"]["status"] == "pass"
    stored = db.get_quality_report(db_conn, workspace_id=ws_id, draft_id=draft_id)
    assert stored is not None
    assert (stored["evaluator_model"], stored["prompt_version"]) == (
        "deterministic",
        "deterministic:v1",
    )
    assert db.get_review_report(db_conn, workspace_id=ws_id, draft_id=draft_id) is None
    assert _ledger_rows(db_conn, ws_id) == before


def test_viewer_cannot_decline(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    bed = _bed(db_conn, "gate2-viewer-decline")
    ws_id, draft_id = str(bed["workspace_id"]), bed["draft"]["id"]
    with _client(monkeypatch) as client:
        hdrs = _login(client, bed["viewer"]["email"])
        body = {"workspace_id": ws_id, "decision": "decline", "note": "no"}
        resp = client.post(f"/api/v1/drafts/{draft_id}/decide", headers=hdrs, json=body)
        too_long = {**body, "note": "x" * 2001}
        long_resp = client.post(f"/api/v1/drafts/{draft_id}/decide", headers=hdrs, json=too_long)
    assert resp.status_code == 403
    assert long_resp.status_code == 422
    row = db.get_draft(db_conn, workspace_id=bed["workspace_id"], draft_id=draft_id)
    assert row is not None and row["status"] == "pass"


def test_verify_claims_preview_then_run(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    bed = _bed(db_conn, "gate2-verify")
    ws_id, draft_id = bed["workspace_id"], bed["draft"]["id"]
    # Two earlier re-verifications of other drafts cost US$ 0.02 and US$ 0.04.
    for cost in ("0.020000", "0.040000"):
        _usage(
            db_conn,
            ws_id,
            stage="verify_claims",
            cost_usd=Decimal(cost),
            entity_type="draft",
            entity_id=uuid.uuid4(),
        )
    db_conn.commit()
    before = _ledger_rows(db_conn, ws_id)
    url = f"/api/v1/drafts/{draft_id}/verify-claims"

    with _client(monkeypatch) as client:
        hdrs = _login(client, bed["viewer"]["email"])
        preview = client.post(url, headers=hdrs, json={"workspace_id": str(ws_id), "preview": True})
        denied = client.post(url, headers=hdrs, json={"workspace_id": str(ws_id)})
        hdrs = _login(client, bed["editor"]["email"])
        with patch("engine.services.verify_claims", return_value={"verified_count": 1}) as run:
            ran = client.post(url, headers=hdrs, json={"workspace_id": str(ws_id)})

    assert preview.status_code == 200
    body = preview.json()
    assert body["claims_count"] == 2  # the seeded draft has two claim rows
    assert body["estimate_usd"] == "0.030000"
    assert body["cost_tracked"] is True
    assert _ledger_rows(db_conn, ws_id) == before
    assert denied.status_code == 403
    assert ran.json() == {"verified_count": 1}
    assert run.call_args.kwargs["draft_id"] == draft_id


def test_verify_claims_preview_unknown_without_history(db_conn: psycopg.Connection[Any]) -> None:
    bed = _bed(db_conn, "gate2-unknown")
    preview = getattr(services, "preview_verify_claims", None)
    assert preview is not None, "services.preview_verify_claims is missing"
    out = preview(
        db_conn,
        workspace_id=bed["workspace_id"],
        draft_id=bed["draft"]["id"],
        user_id=bed["viewer"]["user_id"],
    )
    assert out["estimate_usd"] is None


def test_verify_claims_preview_refuses_other_workspace_and_capability_off(
    db_conn: psycopg.Connection[Any],
) -> None:
    bed = _bed(db_conn, "gate2-deny-a")
    other = _bed(db_conn, "gate2-deny-b")
    before = _ledger_rows(db_conn, bed["workspace_id"])
    with pytest.raises(ValueError, match="not found"):
        services.preview_verify_claims(
            db_conn,
            workspace_id=bed["workspace_id"],
            draft_id=other["draft"]["id"],
            user_id=bed["viewer"]["user_id"],
        )
    services.set_enabled_capabilities(
        db_conn,
        workspace_id=bed["workspace_id"],
        user_id=bed["creator_id"],
        enabled_capabilities=["core-compliance", "team-collab"],
    )
    with pytest.raises(services.CapabilityDisabled):
        services.preview_verify_claims(
            db_conn,
            workspace_id=bed["workspace_id"],
            draft_id=bed["draft"]["id"],
            user_id=bed["viewer"]["user_id"],
        )
    assert _ledger_rows(db_conn, bed["workspace_id"]) == before


def test_studio_view_has_cost_and_publication(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    bed = _bed(db_conn, "gate2-cost")
    ws_id, draft_id = bed["workspace_id"], bed["draft"]["id"]
    # The seeded run spent 0.0125 (brief) + 0.042 (write) + 0.025 (evaluate); a re-verify of
    # this draft is recorded on the same run and tagged to the draft, so the run includes it.
    _usage(
        db_conn,
        ws_id,
        run_id=bed["run_id"],
        stage="verify_claims",
        cost_usd=Decimal("0.030000"),
        entity_type="draft",
        entity_id=draft_id,
    )
    db.upsert_draft_publication(
        db_conn,
        workspace_id=ws_id,
        draft_id=draft_id,
        destination="webhook",
        mode="live",
        status="published",
        title="Varejo",
        url="https://blog.example.com/varejo",
        published_at=datetime(2026, 12, 10, 12, tzinfo=UTC),
    )
    db_conn.commit()

    with _client(monkeypatch) as client:
        _login(client, bed["viewer"]["email"])
        view = client.get(f"/api/v1/drafts/{draft_id}?workspace_id={ws_id}").json()

    assert view.get("cost") == {"run_usd": "0.109500", "draft_usd": "0.030000"}
    assert view["publication"]["url"] == "https://blog.example.com/varejo"
    assert view["publication"]["published_at"].startswith("2026-12-10")
