"""M18-06 S15: open-chat round trip stores proposals; an editor accepts them once (ADR-047)."""

from __future__ import annotations

import asyncio
import hashlib
import os
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import psycopg
import pytest
from starlette.testclient import TestClient

from engine import db, services
from engine.mcp.auth import AiActionPromptRequest, ProposeDraftEditRequest
from engine.mcp.errors import MCPErrorCode
from engine.mcp.server import create_mcp_server
from tests.test_m18_06_ai_actions import _bed, _login, _preview
from tests.test_mcp_research_gate1 import _call_mcp_tool

NEW_BODY = "# Proposed\n\nA tighter opening line, written in the open chat."


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _draft(
    conn: psycopg.Connection[Any], bed: dict[str, Any], who: str = "editor"
) -> dict[str, Any]:
    draft = services.get_draft(
        conn,
        workspace_id=bed["workspace_id"],
        draft_id=bed["draft_id"],
        user_id=bed[who]["user_id"],
    )
    assert draft is not None
    return draft


def _propose(
    conn: psycopg.Connection[Any], bed: dict[str, Any], who: str = "editor", **over: Any
) -> dict[str, Any]:
    draft = _draft(conn, bed)
    args: dict[str, Any] = {
        "base_revision": draft["revision"],
        "base_body_sha256": _sha(str(draft["payload"]["body_md"])),
        "body_md": NEW_BODY,
        "note": "from the open chat",
        **over,
    }
    return services.propose_draft_edit(
        conn,
        workspace_id=bed["workspace_id"],
        draft_id=bed["draft_id"],
        user_id=bed[who]["user_id"],
        **args,
    )


def _accept(
    conn: psycopg.Connection[Any], bed: dict[str, Any], proposal_id: Any, **kw: Any
) -> dict[str, Any]:
    return services.accept_ai_proposal(
        conn,
        workspace_id=bed["workspace_id"],
        draft_id=kw.pop("draft_id", bed["draft_id"]),
        user_id=bed["editor"]["user_id"],
        proposal_id=proposal_id,
        **kw,
    )


def _list(conn: psycopg.Connection[Any], bed: dict[str, Any], who: str = "editor") -> list[Any]:
    return services.list_ai_proposals(
        conn,
        workspace_id=bed["workspace_id"],
        draft_id=bed["draft_id"],
        user_id=bed[who]["user_id"],
    )


def _bundle(monkeypatch: pytest.MonkeyPatch, bed: dict[str, Any]) -> Any:
    monkeypatch.setenv("APP_ENV", "development")
    env = {**os.environ, "MACY_USER_EMAIL": bed["editor"]["email"]}
    return create_mcp_server(mock=False, transport="stdio", env=env)


def test_mcp_round_trip_creates_proposal_only(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    """The prompt equals the preview text; the tool stores a proposal and changes nothing else."""
    bed = _bed(db_conn)
    ws_id, draft_id = str(bed["workspace_id"]), str(bed["draft_id"])
    before = _draft(db_conn, bed)
    bundle = _bundle(monkeypatch, bed)

    preview = _preview(
        db_conn, bed, kind="apply_findings", findings=[{"source": "quality", "index": 0}]
    )
    prompt = asyncio.run(
        bundle.mcp.get_prompt(
            "macy_ai_action",
            {
                "workspace_id": ws_id,
                "draft_id": draft_id,
                "kind": "apply_findings",
                "findings": '[{"source": "quality", "index": 0}]',
            },
        )
    )
    text = prompt.messages[0].content.text
    assert preview["prompt_text"] in text
    assert "macy_propose_draft_edit" in text
    assert preview["base_body_sha256"] in text

    with db_conn.cursor() as cur:
        cur.execute("SELECT count(*) FROM drafts WHERE workspace_id = %s", (bed["workspace_id"],))
        drafts_before = cur.fetchone()
    out = _call_mcp_tool(
        bundle,
        "macy_propose_draft_edit",
        {
            "workspace_id": ws_id,
            "draft_id": draft_id,
            "base_revision": before["revision"],
            "base_body_sha256": preview["base_body_sha256"],
            "body_md": NEW_BODY,
            "title": "A new title",
            "note": "from the open chat",
            "actor_user_id": str(bed["editor"]["user_id"]),
        },
    )
    assert out["ok"] is True

    after = _draft(db_conn, bed)
    assert after["payload"] == before["payload"]
    assert (after["status"], after["revision"]) == (before["status"], before["revision"])
    with db_conn.cursor() as cur:
        cur.execute("SELECT count(*) FROM drafts WHERE workspace_id = %s", (bed["workspace_id"],))
        assert cur.fetchone() == drafts_before
        cur.execute(
            "SELECT type FROM events WHERE workspace_id = %s"
            " AND type IN ('draft.edited', 'draft.decided')",
            (bed["workspace_id"],),
        )
        assert cur.fetchall() == []
    listed = _list(db_conn, bed)
    assert len(listed) == 1
    assert listed[0]["body_md"] == NEW_BODY
    assert listed[0]["title"] == "A new title"
    assert listed[0]["stale"] is False


def test_stale_proposal_flagged(db_conn: psycopg.Connection[Any]) -> None:
    """A proposal on an older body is flagged; accepting it needs confirm_stale."""
    bed = _bed(db_conn)
    old = _propose(db_conn, bed, base_body_sha256=_sha("an older body"))
    fresh = _propose(db_conn, bed)
    by_id = {str(p["id"]): p for p in _list(db_conn, bed)}
    assert by_id[str(old["id"])]["stale"] is True
    assert by_id[str(fresh["id"])]["stale"] is False

    stale_rev = _propose(db_conn, bed, base_revision=99)
    assert {str(p["id"]): p["stale"] for p in _list(db_conn, bed)}[str(stale_rev["id"])] is True

    with pytest.raises(services.AiProposalConflict):
        _accept(db_conn, bed, old["id"])
    assert _draft(db_conn, bed)["payload"]["body_md"] != NEW_BODY
    done = _accept(db_conn, bed, old["id"], confirm_stale=True)
    assert done["payload"]["body_md"] == NEW_BODY


def test_viewer_cannot_propose(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    bed = _bed(db_conn)
    with pytest.raises(PermissionError):
        _propose(db_conn, bed, who="viewer")
    monkeypatch.setenv("APP_ENV", "development")
    bundle = create_mcp_server(mock=False, transport="stdio")
    draft = _draft(db_conn, bed)
    out = _call_mcp_tool(
        bundle,
        "macy_propose_draft_edit",
        {
            "workspace_id": str(bed["workspace_id"]),
            "draft_id": str(bed["draft_id"]),
            "base_revision": draft["revision"],
            "base_body_sha256": _sha(str(draft["payload"]["body_md"])),
            "body_md": NEW_BODY,
            "actor_user_id": str(bed["viewer"]["user_id"]),
        },
    )
    assert out["error"] == MCPErrorCode.PERMISSION_DENIED.value
    assert _list(db_conn, bed) == []


def test_viewer_cannot_discard(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    from engine.api.app import create_api_app

    bed = _bed(db_conn)
    prop = _propose(db_conn, bed)
    ws_id, draft_id = str(bed["workspace_id"]), str(bed["draft_id"])
    with pytest.raises(PermissionError):
        services.discard_ai_proposal(
            db_conn,
            workspace_id=bed["workspace_id"],
            draft_id=bed["draft_id"],
            user_id=bed["viewer"]["user_id"],
            proposal_id=prop["id"],
        )
    monkeypatch.setenv("APP_ENV", "development")
    base = f"/api/v1/drafts/{draft_id}/ai-proposals"
    with TestClient(create_api_app()) as client:
        hdrs = _login(client, bed["viewer"]["email"])
        listed = client.get(base, params={"workspace_id": ws_id})
        discard = client.post(
            f"{base}/{prop['id']}/discard", headers=hdrs, json={"workspace_id": ws_id}
        )
    assert listed.status_code == 200  # a viewer may read the inbox
    assert discard.status_code == 403
    assert discard.json()["code"] == "PERMISSION_DENIED"
    assert len(_list(db_conn, bed)) == 1


def test_accept_refuses_foreign_proposal(db_conn: psycopg.Connection[Any]) -> None:
    """Another workspace's proposal, or the wrong draft, fails as not found."""
    bed_a, bed_b = _bed(db_conn), _bed(db_conn)
    foreign = _propose(db_conn, bed_b)
    own = _propose(db_conn, bed_a)
    with pytest.raises(LookupError):
        _accept(db_conn, bed_a, foreign["id"])
    with pytest.raises(LookupError):
        _accept(db_conn, bed_a, own["id"], draft_id=uuid.uuid4())
    with pytest.raises(LookupError):
        services.discard_ai_proposal(
            db_conn,
            workspace_id=bed_a["workspace_id"],
            draft_id=bed_a["draft_id"],
            user_id=bed_a["editor"]["user_id"],
            proposal_id=foreign["id"],
        )
    assert [str(p["id"]) for p in _list(db_conn, bed_b)] == [str(foreign["id"])]
    assert _draft(db_conn, bed_a)["payload"]["body_md"] != NEW_BODY
    assert _draft(db_conn, bed_b)["payload"]["body_md"] != NEW_BODY


def test_accept_records_proposal_id(db_conn: psycopg.Connection[Any]) -> None:
    bed = _bed(db_conn)
    prop = _propose(db_conn, bed)
    saved = _accept(db_conn, bed, prop["id"])
    assert saved["status"] == "draft"
    assert saved["payload"]["body_md"] == NEW_BODY
    with db_conn.cursor() as cur:
        cur.execute(
            "SELECT payload, actor_user_id FROM events WHERE workspace_id = %s"
            " AND type = 'draft.edited' AND entity_id = %s",
            (bed["workspace_id"], bed["draft_id"]),
        )
        rows = cur.fetchall()
    assert len(rows) == 1
    assert rows[0][0]["proposal_id"] == str(prop["id"])
    assert rows[0][0]["target"] == "chat"
    assert rows[0][1] == bed["editor"]["user_id"]
    with pytest.raises(services.AiProposalConflict):
        _accept(db_conn, bed, prop["id"])
    assert _list(db_conn, bed) == []


def test_discard_removes_from_inbox(db_conn: psycopg.Connection[Any]) -> None:
    bed = _bed(db_conn)
    prop = _propose(db_conn, bed)
    services.discard_ai_proposal(
        db_conn,
        workspace_id=bed["workspace_id"],
        draft_id=bed["draft_id"],
        user_id=bed["editor"]["user_id"],
        proposal_id=prop["id"],
    )
    assert _list(db_conn, bed) == []
    with pytest.raises(services.AiProposalConflict):
        _accept(db_conn, bed, prop["id"])
    with pytest.raises(services.AiProposalConflict):
        services.discard_ai_proposal(
            db_conn,
            workspace_id=bed["workspace_id"],
            draft_id=bed["draft_id"],
            user_id=bed["editor"]["user_id"],
            proposal_id=prop["id"],
        )
    with pytest.raises(ValueError, match="new body"):
        _propose(db_conn, bed, body_md="  ")


def test_prompt_and_mock_edges(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Bad JSON arguments fail plainly; the mock store has no proposals."""
    from mcp.shared.exceptions import MCPError as SDKMCPError

    from engine.mcp.mock_store import MockStore

    bed = _bed(db_conn)
    bundle = _bundle(monkeypatch, bed)
    args = {
        "workspace_id": str(bed["workspace_id"]),
        "draft_id": str(bed["draft_id"]),
        "kind": "change_request",
        "instructions": "Shorter",
    }
    ok = asyncio.run(
        bundle.mcp.get_prompt(
            "macy_ai_action", {**args, "passage": '{"text": "Old", "occurrence": 0}'}
        )
    )
    assert "Shorter" in ok.messages[0].content.text
    for field, raw, msg in (("passage", "{", "must be JSON"), ("findings", "{}", "JSON list")):
        with pytest.raises(SDKMCPError, match=msg):
            asyncio.run(bundle.mcp.get_prompt("macy_ai_action", {**args, field: raw}))
    store = MockStore()
    ids = {
        "workspace_id": bed["workspace_id"],
        "draft_id": bed["draft_id"],
        "user_id": uuid.uuid4(),
    }
    with pytest.raises(ValueError, match="mock"):
        store.propose_draft_edit(
            ProposeDraftEditRequest(**ids, base_revision=0, base_body_sha256="", body_md="x")
        )
    with pytest.raises(ValueError, match="mock"):
        store.ai_action_prompt(AiActionPromptRequest(**ids, kind="improve"))
    with pytest.raises(ValueError, match="longer than 4000"):
        _preview(db_conn, bed, kind="change_request", instructions="x" * 4001)


def test_studio_inbox_routes(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Studio lists, accepts (409 when stale) and discards over /api/v1."""
    from engine.api.app import create_api_app

    bed = _bed(db_conn)
    stale = _propose(db_conn, bed, base_body_sha256=_sha("older"))
    other = _propose(db_conn, bed)
    ws_id = str(bed["workspace_id"])
    base = f"/api/v1/drafts/{bed['draft_id']}/ai-proposals"
    monkeypatch.setenv("APP_ENV", "development")
    with TestClient(create_api_app()) as client:
        hdrs = _login(client, bed["editor"]["email"])
        listed = client.get(base, params={"workspace_id": ws_id}).json()
        refused = client.post(
            f"{base}/{stale['id']}/accept", headers=hdrs, json={"workspace_id": ws_id}
        )
        accepted = client.post(
            f"{base}/{stale['id']}/accept",
            headers=hdrs,
            json={"workspace_id": ws_id, "confirm_stale": True},
        )
        discarded = client.post(
            f"{base}/{other['id']}/discard", headers=hdrs, json={"workspace_id": ws_id}
        )
    assert {p["id"]: p["stale"] for p in listed["proposals"]} == {
        str(stale["id"]): True,
        str(other["id"]): False,
    }
    assert refused.status_code == 409
    assert accepted.status_code == 200
    assert accepted.json()["draft"]["body_md"] == NEW_BODY
    assert discarded.status_code == 200


def test_purge_and_anonymise_cover_ai_proposals(db_conn: psycopg.Connection[Any]) -> None:
    bed = _bed(db_conn)
    keep, old = _propose(db_conn, bed), _propose(db_conn, bed)
    with db_conn.cursor() as cur:
        cur.execute(
            "UPDATE ai_proposals SET created_at = %s WHERE workspace_id = %s AND id = %s",
            (datetime.now(UTC) - timedelta(days=120), bed["workspace_id"], old["id"]),
        )
    db_conn.commit()  # the retention role is another connection
    with db.get_connection(os.environ["RETENTION_DATABASE_URL"]) as retention:
        purged = db.purge_expired_data(
            retention, now=datetime.now(UTC), workspace_id=bed["workspace_id"]
        )
    assert purged["ai_proposals_deleted"] == 1
    assert [str(p["id"]) for p in _list(db_conn, bed)] == [str(keep["id"])]

    result = db.anonymise_user_record(db_conn, user_id=bed["editor"]["user_id"])
    assert result["ai_proposals_scrubbed"] == 1
    with db_conn.cursor() as cur:
        cur.execute(
            "SELECT note FROM ai_proposals WHERE workspace_id = %s AND id = %s",
            (bed["workspace_id"], keep["id"]),
        )
        assert cur.fetchone() == (None,)


@pytest.mark.parametrize(
    ("over", "match"),
    [
        ({"body_md": "x" * 200_001}, "body_md is longer than 200000"),
        ({"title": "x" * 301}, "title is longer than 300"),
        ({"meta_description": "x" * 501}, "meta_description is longer than 500"),
        ({"note": "x" * 2_001}, "note is longer than 2000"),
        ({"base_body_sha256": "nope"}, "SHA-256"),
        ({"base_revision": -1}, "base_revision"),
    ],
)
def test_propose_refuses_oversized_or_malformed(
    db_conn: psycopg.Connection[Any], over: dict[str, Any], match: str
) -> None:
    bed = _bed(db_conn)
    with pytest.raises(ValueError, match=match):
        _propose(db_conn, bed, **over)
    assert _list(db_conn, bed) == []


def test_pending_proposals_are_capped(db_conn: psycopg.Connection[Any]) -> None:
    bed = _bed(db_conn)
    for _ in range(services.MAX_PENDING_PROPOSALS):
        _propose(db_conn, bed)
    with pytest.raises(ValueError, match="pending proposals"):
        _propose(db_conn, bed)


@pytest.mark.parametrize("status", ["approved", "evaluating", "published"])
def test_accept_refused_on_a_locked_draft(db_conn: psycopg.Connection[Any], status: str) -> None:
    """A draft past Gate 2 or under check cannot take an edit; the proposal stays pending."""
    bed = _bed(db_conn)
    prop = _propose(db_conn, bed)
    with db_conn.cursor() as cur:
        cur.execute(
            "UPDATE drafts SET status = %s WHERE workspace_id = %s AND id = %s",
            (status, bed["workspace_id"], bed["draft_id"]),
        )
    with pytest.raises(ValueError, match="cannot be edited"):
        _accept(db_conn, bed, prop["id"])
    assert [str(p["id"]) for p in _list(db_conn, bed)] == [str(prop["id"])]


def test_accept_of_a_proposal_stale_by_revision_needs_confirm(
    db_conn: psycopg.Connection[Any],
) -> None:
    """#207: accept uses the same stale rule as the list: another base revision counts."""
    bed = _bed(db_conn)
    prop = _propose(db_conn, bed, base_revision=_draft(db_conn, bed)["revision"] + 1)
    assert prop["stale"] is True
    with pytest.raises(services.AiProposalConflict, match="confirm"):
        _accept(db_conn, bed, prop["id"])
    assert [str(p["id"]) for p in _list(db_conn, bed)] == [str(prop["id"])]
    assert _accept(db_conn, bed, prop["id"], confirm_stale=True)["payload"]["body_md"] == NEW_BODY


@pytest.mark.parametrize("status", ["approved", "evaluating", "published", "declined"])
def test_propose_on_a_locked_draft_is_refused(
    db_conn: psycopg.Connection[Any], status: str
) -> None:
    """#207: a proposal that could never be accepted is not stored."""
    bed = _bed(db_conn)
    with db_conn.cursor() as cur:
        cur.execute(
            "UPDATE drafts SET status = %s WHERE workspace_id = %s AND id = %s",
            (status, bed["workspace_id"], bed["draft_id"]),
        )
    stored = None
    with pytest.raises(ValueError, match="cannot take proposals"):
        stored = _propose(db_conn, bed)
    assert stored is None
    assert _list(db_conn, bed) == []


def test_accept_locks_the_draft_until_the_write(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    """A save from another connection waits while accept checks and writes (no lost update)."""
    bed = _bed(db_conn)
    prop = _propose(db_conn, bed)
    db_conn.commit()
    real = db.decide_ai_proposal
    seen: list[bool] = []

    def decide_then_try_a_save(*args: Any, **kwargs: Any) -> Any:
        # Runs after the stale check and before the write: a second session must block.
        with db.get_connection() as other:
            other.execute("SET lock_timeout = '300ms'")
            try:
                other.execute(
                    "UPDATE drafts SET payload = payload WHERE workspace_id = %s AND id = %s",
                    (bed["workspace_id"], bed["draft_id"]),
                )
                seen.append(False)
            except psycopg.errors.LockNotAvailable:
                seen.append(True)
        return real(*args, **kwargs)

    monkeypatch.setattr(db, "decide_ai_proposal", decide_then_try_a_save)
    _accept(db_conn, bed, prop["id"])
    assert seen == [True]


def test_accept_refuses_a_body_changed_since_the_check(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    """The write re-checks the body (S4 guard): a save after the stale check still loses."""
    bed = _bed(db_conn)
    prop = _propose(db_conn, bed)
    real = db.decide_ai_proposal

    def decide_after_a_save(conn: Any, **kwargs: Any) -> Any:
        db.update_draft_payload(
            conn,
            workspace_id=bed["workspace_id"],
            draft_id=bed["draft_id"],
            changes={"body_md": "Someone else edited this"},
        )
        return real(conn, **kwargs)

    monkeypatch.setattr(db, "decide_ai_proposal", decide_after_a_save)
    with pytest.raises(services.DraftChanged):
        _accept(db_conn, bed, prop["id"])
    monkeypatch.undo()
    assert _draft(db_conn, bed)["payload"]["body_md"] != NEW_BODY
    assert [str(p["id"]) for p in _list(db_conn, bed)] == [str(prop["id"])]


def test_accept_maps_a_missed_update_to_conflict(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    """When the guarded UPDATE matches no row, accept gives DraftChanged and stays pending."""
    bed = _bed(db_conn)
    prop = _propose(db_conn, bed)
    monkeypatch.setattr(db, "update_draft_payload", lambda *a, **k: None)
    with pytest.raises(services.DraftChanged, match="changed after the AI read it"):
        _accept(db_conn, bed, prop["id"])
    monkeypatch.undo()
    assert [str(p["id"]) for p in _list(db_conn, bed)] == [str(prop["id"])]


def test_list_proposals_of_a_missing_draft_is_not_found(db_conn: psycopg.Connection[Any]) -> None:
    """A draft id that does not exist in the workspace gives not found, not an empty list."""
    bed = _bed(db_conn)
    with pytest.raises(LookupError, match="not found"):
        services.list_ai_proposals(
            db_conn,
            workspace_id=bed["workspace_id"],
            draft_id=uuid.uuid4(),
            user_id=bed["editor"]["user_id"],
        )


def test_propose_on_an_older_revision_is_refused(db_conn: psycopg.Connection[Any]) -> None:
    """#221: accept could never save a proposal on an older revision, so none is stored."""
    bed = _bed(db_conn)
    row = db.get_draft(db_conn, workspace_id=bed["workspace_id"], draft_id=bed["draft_id"])
    assert row is not None
    db.create_next_draft_revision(
        db_conn,
        workspace_id=bed["workspace_id"],
        brief_id=row["brief_id"],
        prompt_version=row["prompt_version"],
        schema_version=row["schema_version"],
        payload=row["payload"],
        claims=[],
        status="revision",
        revision=row["revision"] + 1,
    )
    with pytest.raises(ValueError, match="not the latest revision"):
        _propose(db_conn, bed)
    assert _list(db_conn, bed) == []


def test_accept_after_a_newer_revision_is_refused(db_conn: psycopg.Connection[Any]) -> None:
    """#221 review: a proposal stored before a new revision can never be saved: say so."""
    bed = _bed(db_conn)
    prop = _propose(db_conn, bed)
    row = db.get_draft(db_conn, workspace_id=bed["workspace_id"], draft_id=bed["draft_id"])
    assert row is not None
    db.create_next_draft_revision(
        db_conn,
        workspace_id=bed["workspace_id"],
        brief_id=row["brief_id"],
        prompt_version=row["prompt_version"],
        schema_version=row["schema_version"],
        payload=row["payload"],
        claims=[],
        status="revision",
        revision=row["revision"] + 1,
    )
    with pytest.raises(ValueError, match="not the latest revision"):
        _accept(db_conn, bed, prop["id"], confirm_stale=True)
    assert [str(p["id"]) for p in _list(db_conn, bed)] == [str(prop["id"])]


def test_accept_that_loses_the_save_race_gets_the_proposal_hint(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    """#221: the 409 tells the user to reload and compare, not to run an AI action again."""
    from engine.api.app import create_api_app

    bed = _bed(db_conn)
    prop = _propose(db_conn, bed)
    ws_id = str(bed["workspace_id"])
    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.setattr(db, "update_draft_payload", lambda *a, **k: None)
    with TestClient(create_api_app()) as client:
        hdrs = _login(client, bed["editor"]["email"])
        res = client.post(
            f"/api/v1/drafts/{bed['draft_id']}/ai-proposals/{prop['id']}/accept",
            headers=hdrs,
            json={"workspace_id": ws_id},
        )
    assert res.status_code == 409
    assert res.json()["code"] == "DRAFT_CHANGED"
    assert res.json()["recovery_hint"] == (
        "Reload the draft, compare it with the proposal and accept it again."
    )
