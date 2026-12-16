"""M18-06 S14 Red->Green tests: import and adapt an external draft from Studio (#143)."""

from __future__ import annotations

import uuid
from decimal import Decimal
from typing import Any

import psycopg
import pytest

from engine import db, services
from engine.contracts import BrandProfile
from engine.integrations.config import set_workspace_integration
from tests.test_m11_03_adapt_surfaces import _sample_markdown_with_source
from tests.test_m16_01_admin_api import _client, _login, team  # noqa: F401 - pytest fixture
from tests.test_schema_constraints import _create_user, _seed_draft_chain

IMPORT = "/api/v1/drafts/import"
GATE_VERDICTS = ("pass", "revision", "reject")  # Gate 2 outcomes; never approved or published
PLAIN_MD = "# Fechamento de caixa sem retrabalho\n\n" + (
    "Conferir o caixa todo dia evita diferenças no fim do mês. " * 40
)


def _import_as_editor(
    bed: dict[str, Any], monkeypatch: pytest.MonkeyPatch, body: dict[str, Any]
) -> Any:
    with _client(monkeypatch) as client:
        return client.post(IMPORT, json=body, headers=_login(client, bed["editor_email"]))


def _first_import(client: Any, hdrs: dict[str, str], ws: uuid.UUID) -> Any:
    first = client.post(IMPORT, json={"workspace_id": str(ws), "body_md": PLAIN_MD}, headers=hdrs)
    assert first.status_code == 201, first.text
    return first.json()


def _count(conn: psycopg.Connection[Any], table: str, ws_id: uuid.UUID) -> int:
    with conn.cursor() as cur:
        cur.execute(f"SELECT count(*) FROM {table} WHERE workspace_id = %s", (ws_id,))  # noqa: S608
        row = cur.fetchone()
    assert row is not None
    return int(row[0])


@pytest.fixture
def adapt_ready(team: dict[str, Any], db_conn: psycopg.Connection[Any]) -> dict[str, Any]:  # noqa: F811
    """Brand, campaign (US$ 1.00 monthly cap) and the zero-cost fake LLM."""
    ws, admin = team["workspace_id"], team["admin"]
    services.save_brand(
        db_conn,
        workspace_id=ws,
        user_id=admin,
        profile=BrandProfile(
            brand_name="Shop Systems",
            target_persona="Store managers",
            canonical_domain="shop.example.com",
            voice="Plain and precise",
            positioning="Shop Systems runs the till and the fiscal notes.",
        ),
    )
    services.save_campaign(
        db_conn,
        workspace_id=ws,
        user_id=admin,
        name="Shop",
        locale="pt-BR",
        market="BR",
        articles_per_week=1,
        schedule_cron="0 8 * * 1",
        monthly_cap_usd="1.00",
        run_cap_usd="1.00",
    )
    set_workspace_integration(db_conn, workspace_id=ws, port="llm", plugin="fake", updated_by=admin)
    db_conn.commit()
    return team


def test_m18_06_import_draft_enters_gate2_as_a_draft(
    adapt_ready: dict[str, Any],
    db_conn: psycopg.Connection[Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    ws = adapt_ready["workspace_id"]
    body = {
        "workspace_id": str(ws),
        "body_md": PLAIN_MD,
        "format": "blog",
        "file_path": "/etc/hosts",  # never forwarded: the server reads no files
    }
    resp = _import_as_editor(adapt_ready, monkeypatch, body)
    assert resp.status_code == 201, resp.text
    out = resp.json()
    assert out["title"] == "Fechamento de caixa sem retrabalho"
    draft = db.get_draft(db_conn, workspace_id=ws, draft_id=uuid.UUID(out["draft_id"]))
    assert draft is not None
    assert draft["status"] in GATE_VERDICTS
    assert out["status"] == draft["status"]
    assert draft["prompt_version"] == "external-import:v1"
    # deterministic_only defaults to true: no LLM judge, so nothing is spent.
    assert _count(db_conn, "usage_ledger", ws) == 0


@pytest.mark.parametrize("adapt", [False, True])
def test_m18_06_import_viewer_is_denied(
    team: dict[str, Any],  # noqa: F811
    db_conn: psycopg.Connection[Any],
    monkeypatch: pytest.MonkeyPatch,
    adapt: bool,
) -> None:
    ws = team["workspace_id"]
    body = {"workspace_id": str(ws), "body_md": _sample_markdown_with_source(), "adapt": adapt}
    with _client(monkeypatch) as client:
        resp = client.post(IMPORT, json=body, headers=_login(client, team["viewer_email"]))
    assert resp.status_code == 403
    assert resp.json()["code"] == "PERMISSION_DENIED"
    assert _count(db_conn, "drafts", ws) == 0


def test_m18_06_import_is_tenant_scoped_and_size_limited(
    team: dict[str, Any],  # noqa: F811
    db_conn: psycopg.Connection[Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    other = services.create_workspace(db_conn, slug=f"ws-s14-{uuid.uuid4().hex[:8]}", name="Other")
    with db_conn.cursor() as cur:
        foreign_ws, _, foreign_brief = _seed_draft_chain(cur, "s14-foreign", _create_user(cur))
    db_conn.commit()
    md = _sample_markdown_with_source()
    with _client(monkeypatch) as client:
        hdrs = _login(client, team["editor_email"])
        foreign = client.post(
            IMPORT, json={"workspace_id": str(other["workspace_id"]), "body_md": md}, headers=hdrs
        )
        bad_brief = client.post(
            IMPORT,
            json={
                "workspace_id": str(team["workspace_id"]),
                "body_md": md,
                "brief_id": str(foreign_brief),  # a real brief of another workspace
            },
            headers=hdrs,
        )
        too_big = client.post(
            IMPORT,
            json={"workspace_id": str(team["workspace_id"]), "body_md": "x" * 200_001},
            headers=hdrs,
        )
    assert foreign.status_code == 403
    assert bad_brief.status_code == 400
    assert too_big.status_code == 422
    assert _count(db_conn, "drafts", other["workspace_id"]) == 0
    assert _count(db_conn, "drafts", foreign_ws) == 0
    assert _count(db_conn, "drafts", team["workspace_id"]) == 0


def test_m18_06_import_adapt_maps_to_adapt_service(
    adapt_ready: dict[str, Any],
    db_conn: psycopg.Connection[Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    ws = adapt_ready["workspace_id"]
    body = {"workspace_id": str(ws), "body_md": _sample_markdown_with_source(), "adapt": True}
    resp = _import_as_editor(adapt_ready, monkeypatch, body)
    assert resp.status_code == 201, resp.text
    out = resp.json()
    assert {"uniqueness", "adapted_markdown"} <= set(out)
    draft = db.get_draft(db_conn, workspace_id=ws, draft_id=uuid.UUID(out["draft_id"]))
    assert draft is not None
    assert draft["status"] in GATE_VERDICTS
    # The rewrite went through the ledger (fake LLM, US$ 0).
    with db_conn.cursor() as cur:
        cur.execute(
            "SELECT stage, vendor, cost_usd FROM usage_ledger WHERE workspace_id = %s", (ws,)
        )
        assert cur.fetchall() == [("write", "fake", Decimal("0.000000"))]


@pytest.mark.parametrize(
    "extra", [{"adapt": True}, {"deterministic_only": False}], ids=["adapt", "llm_judge"]
)
def test_m18_06_import_paid_paths_check_the_monthly_cap_first(
    adapt_ready: dict[str, Any],
    db_conn: psycopg.Connection[Any],
    monkeypatch: pytest.MonkeyPatch,
    extra: dict[str, Any],
) -> None:
    ws = adapt_ready["workspace_id"]
    db.record_usage(
        db_conn,
        workspace_id=ws,
        stage="write",
        kind="llm",
        vendor="openrouter",
        cost_usd=Decimal("1.00"),
    )
    db_conn.commit()
    body = {"workspace_id": str(ws), "body_md": _sample_markdown_with_source(), **extra}
    with _client(monkeypatch) as client:
        resp = client.post(IMPORT, json=body, headers=_login(client, adapt_ready["editor_email"]))
    assert resp.status_code == 402, resp.text
    assert resp.json()["code"] == "BUDGET_CAP_EXCEEDED"
    assert _count(db_conn, "drafts", ws) == 0
    assert _count(db_conn, "usage_ledger", ws) == 1


@pytest.mark.parametrize(
    "extra",
    [{"format": "../../etc/x"}, {"format": "blog/../x"}, {"adapt": True, "brief_id": "B"}],
    ids=["format_traversal", "format_nested", "adapt_with_brief"],
)
def test_m18_06_import_refuses_bad_options_before_any_write(
    adapt_ready: dict[str, Any],
    db_conn: psycopg.Connection[Any],
    monkeypatch: pytest.MonkeyPatch,
    extra: dict[str, Any],
) -> None:
    ws = adapt_ready["workspace_id"]
    with _client(monkeypatch) as client:
        hdrs = _login(client, adapt_ready["editor_email"])
        first = _first_import(client, hdrs, ws)
        body = {"workspace_id": str(ws), "body_md": PLAIN_MD, **extra}
        if body.get("brief_id") == "B":
            body["brief_id"] = first["brief_id"]
        resp = client.post(IMPORT, json=body, headers=hdrs)
    assert resp.status_code == 422, resp.text
    assert _count(db_conn, "drafts", ws) == 1


def test_m18_06_import_llm_judge_checks_the_brief_run_cap_first(
    adapt_ready: dict[str, Any],
    db_conn: psycopg.Connection[Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    ws = adapt_ready["workspace_id"]
    with _client(monkeypatch) as client:
        hdrs = _login(client, adapt_ready["editor_email"])
        first = _first_import(client, hdrs, ws)
        run_id = uuid.UUID(first["run_id"])
        db.record_usage(
            db_conn,
            workspace_id=ws,
            run_id=run_id,
            stage="write",
            kind="llm",
            vendor="openrouter",
            cost_usd=Decimal("0.50"),
        )
        with db_conn.cursor() as cur:
            cur.execute("UPDATE runs SET run_cap_usd = 0.50 WHERE id = %s", (run_id,))
        db_conn.commit()
        body = {
            "workspace_id": str(ws),
            "body_md": PLAIN_MD,
            "brief_id": first["brief_id"],
            "deterministic_only": False,
        }
        resp = client.post(IMPORT, json=body, headers=hdrs)
    assert resp.status_code == 402, resp.text
    assert resp.json()["code"] == "BUDGET_CAP_EXCEEDED"
    assert _count(db_conn, "drafts", ws) == 1
    with db_conn.cursor() as cur:
        cur.execute("SELECT status, blocked_reason FROM runs WHERE id = %s", (run_id,))
        assert cur.fetchone() == ("blocked", "cap_reached")  # F17 AC2


def test_m18_06_import_records_the_gate1_decision(
    adapt_ready: dict[str, Any],
    db_conn: psycopg.Connection[Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Importing without a brief is the Gate 1 decision: a topic.decided event names the editor."""
    ws = adapt_ready["workspace_id"]
    with _client(monkeypatch) as client:
        hdrs = _login(client, adapt_ready["editor_email"])
        resp = client.post(
            IMPORT, json={"workspace_id": str(ws), "body_md": PLAIN_MD}, headers=hdrs
        )
    assert resp.status_code == 201, resp.text
    with db_conn.cursor() as cur:
        cur.execute(
            "SELECT actor_user_id, payload->>'decision', payload->>'source' FROM events"
            " WHERE workspace_id = %s AND type = 'topic.decided'",
            (ws,),
        )
        assert cur.fetchall() == [(adapt_ready["editor"], "approved", "external-import")]


def test_m18_06_import_failed_rewrite_leaves_no_source_documents(
    adapt_ready: dict[str, Any],
    db_conn: psycopg.Connection[Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from engine.production import rewrite

    def _boom(*_a: Any, **_k: Any) -> Any:
        raise RuntimeError("rewrite failed")

    monkeypatch.setattr(rewrite, "rewrite_draft", _boom)
    ws = adapt_ready["workspace_id"]
    with pytest.raises(RuntimeError, match="rewrite failed"):
        services.adapt_draft_for_workspace(
            db_conn,
            workspace_id=ws,
            user_id=adapt_ready["editor"],
            markdown_text=_sample_markdown_with_source(),
        )
    assert _count(db_conn, "documents", ws) == 0
    assert _count(db_conn, "research_records", ws) == 0
