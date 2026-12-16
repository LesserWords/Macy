"""M15-03 tests: Draft Studio edit service and /api/v1/drafts/{id} routes (ADR-036, ADR-037)."""

from __future__ import annotations

import hashlib
import uuid
from decimal import Decimal
from typing import Any
from unittest.mock import patch

import psycopg
import pytest
from starlette.testclient import TestClient

from engine import budget, db, passwords, services
from tests.test_draft_review import _seed_draft_review_bed

PASSWORD = "StudioPass!2026"  # noqa: S105


def _bed(conn: psycopg.Connection[Any], tag: str, **kwargs: Any) -> dict[str, Any]:
    bed = _seed_draft_review_bed(conn, tag, **kwargs)
    ws_id, admin = bed["workspace_id"], bed["creator_id"]
    services.set_enabled_capabilities(
        conn,
        workspace_id=ws_id,
        user_id=admin,
        enabled_capabilities=["core-compliance", "editorial-pipeline", "team-collab"],
    )
    for role in ("editor", "viewer"):
        email = f"{role}-{uuid.uuid4().hex[:6]}@example.com"
        user = db.create_or_get_user(conn, email=email)
        services.set_workspace_member_role(
            conn, workspace_id=ws_id, actor_user_id=admin, target_user_id=user["user_id"], role=role
        )
        db.set_user_password_hash(
            conn, user_id=user["user_id"], password_hash=passwords.hash_password(PASSWORD)
        )
        bed[role] = {"user_id": user["user_id"], "email": email}
    conn.commit()
    return bed


def _login(client: TestClient, email: str) -> dict[str, str]:
    resp = client.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD})
    assert resp.status_code == 200
    return {"X-CSRF-Token": resp.cookies["macy_csrf"]}


def test_edit_returns_draft_to_quality_check(db_conn: psycopg.Connection[Any]) -> None:
    """A human edit changes the payload, resets status to draft, and blocks Gate 2."""
    bed = _bed(db_conn, "edit")
    ws_id, draft_id = bed["workspace_id"], bed["draft"]["id"]
    before = bed["draft"]["payload"]

    out = services.edit_draft(
        db_conn,
        workspace_id=ws_id,
        draft_id=draft_id,
        user_id=bed["editor"]["user_id"],
        changes={"body_md": "# Novo texto\n\nCorrigido pelo editor."},
    )

    assert out["status"] == "draft"
    assert out["payload"]["body_md"] == "# Novo texto\n\nCorrigido pelo editor."
    assert out["payload"]["title"] == before["title"]
    assert out["revision"] == bed["draft"]["revision"]
    with pytest.raises(LookupError, match="not found"):
        services.edit_draft(
            db_conn,
            workspace_id=ws_id,
            draft_id=uuid.uuid4(),
            user_id=bed["editor"]["user_id"],
            changes={"title": "Outro"},
        )
    events = db.list_events(db_conn, workspace_id=ws_id, event_type="draft.edited")
    assert events[0]["payload"]["fields"] == ["body_md"]
    assert events[0]["actor_user_id"] == bed["editor"]["user_id"]
    with pytest.raises(ValueError, match="expected 'pass'"):
        services.decide_draft(
            db_conn,
            workspace_id=ws_id,
            draft_id=draft_id,
            decision="approved",
            user_id=bed["creator_id"],
        )


@pytest.mark.parametrize("status", ["approved", "published", "declined", "evaluating"])
def test_edit_refuses_final_older_or_empty(db_conn: psycopg.Connection[Any], status: str) -> None:
    """Final, in-flight, older, or empty edits are refused and change nothing."""
    bed = _bed(db_conn, f"refuse-{status}", draft_status=status)
    ws_id, draft = bed["workspace_id"], bed["draft"]
    editor = bed["editor"]["user_id"]

    with pytest.raises(ValueError, match="cannot be edited"):
        services.edit_draft(
            db_conn,
            workspace_id=ws_id,
            draft_id=draft["id"],
            user_id=editor,
            changes={"title": "Outro título"},
        )
    db.transition_draft_status(
        db_conn,
        workspace_id=ws_id,
        draft_id=draft["id"],
        expected_statuses=(status,),
        new_status="pass",
    )
    for changes in ({"title": "  "}, {}, {"slug": "nope"}):
        with pytest.raises(ValueError):
            services.edit_draft(
                db_conn, workspace_id=ws_id, draft_id=draft["id"], user_id=editor, changes=changes
            )
    db.create_next_draft_revision(
        db_conn,
        workspace_id=ws_id,
        brief_id=draft["brief_id"],
        prompt_version="w:v1",
        schema_version=1,
        payload=draft["payload"],
        claims=[],
        status="pass",
        revision=1,
    )
    with pytest.raises(ValueError, match="latest revision"):
        services.edit_draft(
            db_conn,
            workspace_id=ws_id,
            draft_id=draft["id"],
            user_id=editor,
            changes={"title": "Outro título"},
        )
    row = db.get_draft(db_conn, workspace_id=ws_id, draft_id=draft["id"])
    assert row is not None
    assert row["payload"]["title"] == draft["payload"]["title"]


def test_edit_refuses_stale_body(db_conn: psycopg.Connection[Any]) -> None:
    """With expected_body_sha256, an edit over a body saved meanwhile is a conflict."""
    bed = _bed(db_conn, "stale")
    ws_id, draft_id = bed["workspace_id"], bed["draft"]["id"]
    editor = bed["editor"]["user_id"]
    read = str(bed["draft"]["payload"]["body_md"])
    read_sha = hashlib.sha256(read.encode("utf-8")).hexdigest()
    services.edit_draft(
        db_conn,
        workspace_id=ws_id,
        draft_id=draft_id,
        user_id=bed["creator_id"],
        changes={"body_md": "# Outro editor\n\nSalvou primeiro."},
    )

    with pytest.raises(services.DraftChanged):
        services.edit_draft(
            db_conn,
            workspace_id=ws_id,
            draft_id=draft_id,
            user_id=editor,
            changes={"body_md": "# Proposta"},
            expected_body_sha256=read_sha,
        )

    row = db.get_draft(db_conn, workspace_id=ws_id, draft_id=draft_id)
    assert row is not None
    assert row["payload"]["body_md"] == "# Outro editor\n\nSalvou primeiro."
    now_sha = hashlib.sha256(row["payload"]["body_md"].encode("utf-8")).hexdigest()
    out = services.edit_draft(
        db_conn,
        workspace_id=ws_id,
        draft_id=draft_id,
        user_id=editor,
        changes={"body_md": "# Proposta"},
        expected_body_sha256=now_sha,
    )
    assert out["payload"]["body_md"] == "# Proposta"


def test_draft_studio_routes_roundtrip(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Editor reads, edits, checks, and publishes through the draft routes; `/fix` is gone."""
    from engine.api.app import create_api_app

    bed = _bed(db_conn, "routes")
    ws_id, draft_id = str(bed["workspace_id"]), bed["draft"]["id"]
    monkeypatch.setenv("APP_ENV", "development")

    with TestClient(create_api_app()) as client:
        hdrs = _login(client, bed["editor"]["email"])
        view = client.get(f"/api/v1/drafts/{draft_id}?workspace_id={ws_id}")
        assert view.status_code == 200
        body = view.json()
        assert body["draft"]["title"] == bed["draft"]["payload"]["title"]
        assert "---" not in body["draft"]["body_md"].split("\n", 1)[0]
        assert body["claims"][0]["text"]
        assert body["checklist"]["findings"][0]["criterion"] == "clarity_and_structure"
        assert body["checklist"]["checks"]["language_match"]["passed"] is True
        assert "can_ask_ai_fix" not in body
        assert "review" in body

        patch_body = {"workspace_id": ws_id, "title": "Título novo"}
        assert client.patch(f"/api/v1/drafts/{draft_id}", json=patch_body).status_code == 403
        too_long = {"workspace_id": ws_id, "title": "x" * 301}
        assert (
            client.patch(f"/api/v1/drafts/{draft_id}", headers=hdrs, json=too_long).status_code
            == 422
        )
        edited = client.patch(f"/api/v1/drafts/{draft_id}", headers=hdrs, json=patch_body)
        assert edited.status_code == 200
        assert edited.json()["draft"]["status"] == "draft"
        assert edited.json()["draft"]["title"] == "Título novo"

        ws = {"workspace_id": ws_id}
        with patch("engine.services.evaluate_draft", return_value={"verdict": "pass"}) as ev:
            assert client.post(
                f"/api/v1/drafts/{draft_id}/check", headers=hdrs, json=ws
            ).json() == {"verdict": "pass"}
        assert ev.call_args.kwargs["draft_id"] == draft_id

        fix_body = {**ws, "criteria": ["clarity_and_structure"]}
        gone = client.post(f"/api/v1/drafts/{draft_id}/fix", headers=hdrs, json=fix_body)
        assert gone.status_code == 404

        with patch("engine.services.publish_draft", return_value={"status": "published"}) as pub:
            published = client.post(f"/api/v1/drafts/{draft_id}/publish", headers=hdrs, json=ws)
        assert published.json() == {"status": "published"}
        assert pub.call_args.kwargs["draft_id"] == draft_id


def test_viewer_cannot_change_draft(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Viewer gets 403 PERMISSION_DENIED on every write route; the draft does not change."""
    from engine.api.app import create_api_app

    bed = _bed(db_conn, "viewer")
    ws_id, draft_id = str(bed["workspace_id"]), bed["draft"]["id"]
    monkeypatch.setenv("APP_ENV", "development")

    with TestClient(create_api_app()) as client:
        hdrs = _login(client, bed["viewer"]["email"])
        assert client.get(f"/api/v1/drafts/{draft_id}?workspace_id={ws_id}").status_code == 200
        ws = {"workspace_id": ws_id}
        calls = [
            client.patch(f"/api/v1/drafts/{draft_id}", headers=hdrs, json={**ws, "title": "X"}),
            client.post(f"/api/v1/drafts/{draft_id}/check", headers=hdrs, json=ws),
            client.post(
                f"/api/v1/drafts/{draft_id}/ai-actions",
                headers=hdrs,
                json={**ws, "kind": "improve", "target": "integrated"},
            ),
            client.post(f"/api/v1/drafts/{draft_id}/publish", headers=hdrs, json=ws),
        ]
    for resp in calls:
        assert resp.status_code == 403
        assert resp.json()["code"] == "PERMISSION_DENIED"
    row = db.get_draft(db_conn, workspace_id=bed["workspace_id"], draft_id=draft_id)
    assert row is not None
    assert (row["status"], row["payload"]["title"]) == ("pass", bed["draft"]["payload"]["title"])


def test_budget_cap_is_plain_language(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    """A budget stop on an AI action returns 402 BUDGET_CAP_EXCEEDED with a hint and no trace."""
    from engine.api.app import create_api_app

    bed = _bed(db_conn, "budget")
    ws_id, draft_id = str(bed["workspace_id"]), bed["draft"]["id"]
    monkeypatch.setenv("APP_ENV", "development")
    cap = budget.MonthlyCapReached(uuid.uuid4(), Decimal("1.00"), Decimal("2.00"))

    with TestClient(create_api_app()) as client:
        hdrs = _login(client, bed["editor"]["email"])
        with patch("engine.services.run_ai_action", side_effect=cap) as run:
            resp = client.post(
                f"/api/v1/drafts/{draft_id}/ai-actions",
                headers=hdrs,
                json={"workspace_id": ws_id, "kind": "improve", "target": "integrated"},
            )
    assert run.call_args.kwargs["draft_id"] == draft_id
    assert resp.status_code == 402
    payload = resp.json()
    assert payload["code"] == "BUDGET_CAP_EXCEEDED"
    assert payload["recovery_hint"]
    assert "Traceback" not in resp.text
    assert "USD" not in payload["user_message"]
