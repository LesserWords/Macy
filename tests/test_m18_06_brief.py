"""M18-06 S9: brief panel — view, regenerate at a depth, revise with notes, write a draft."""

from __future__ import annotations

import json
import math
import uuid
from decimal import Decimal
from typing import Any
from unittest.mock import patch

import psycopg
import pytest
from starlette.testclient import TestClient

from engine import budget, cli, db, services
from engine.integrations.fakes import FakeLLM
from tests.test_m18_06_ai_actions import _bed, _login

NOTES = "Open with the stock-out numbers and cut the history section."


class _RecordingLLM(FakeLLM):
    """Keeps the prompts it was sent; answers like the fake LLM."""

    def __init__(self) -> None:
        super().__init__()
        self.prompts: list[str] = []

    def complete(self, prompt: str, schema: type[Any] | None = None) -> dict[str, Any]:
        self.prompts.append(prompt)
        return super().complete(prompt, schema)


class _NoCallLLM(FakeLLM):
    def complete(self, prompt: str, schema: type[Any] | None = None) -> dict[str, Any]:
        raise AssertionError("the LLM must not be called")


def _ids(bed: dict[str, Any]) -> dict[str, Any]:
    return {
        "workspace_id": bed["workspace_id"],
        "brief_id": uuid.UUID(str(bed["brief_row"]["id"])),
        "user_id": bed["editor"]["user_id"],
    }


def _run(conn: psycopg.Connection[Any], bed: dict[str, Any], **kwargs: Any) -> dict[str, Any]:
    params: dict[str, Any] = {
        "kind": "regenerate_brief",
        "target": "integrated",
        "confirm_unknown_cost": True,
        "offline": True,
        "llm_adapter": FakeLLM(),
        **kwargs,
    }
    return services.run_brief_ai_action(conn, **{**_ids(bed), **params})


def _preview(conn: psycopg.Connection[Any], bed: dict[str, Any], **kwargs: Any) -> dict[str, Any]:
    return services.build_brief_ai_action(
        conn, **{**_ids(bed), "kind": "regenerate_brief", **kwargs}
    )


def _count(conn: psycopg.Connection[Any], table: str, ws_id: uuid.UUID) -> int:
    with conn.cursor() as cur:
        cur.execute(
            f"SELECT count(*) FROM {table} WHERE workspace_id = %s",  # noqa: S608 - fixed names
            (ws_id,),
        )
        row = cur.fetchone()
    assert row is not None
    return int(row[0])


def _paid_rows(
    conn: psycopg.Connection[Any], ws_id: uuid.UUID, stage: str, outputs: tuple[int, ...]
) -> None:
    for out in outputs:
        db.record_usage(
            conn,
            workspace_id=ws_id,
            stage=stage,
            kind="llm",
            vendor="openrouter",
            model="anthropic/claude-opus-5.5",
            input_tokens=1000,
            output_tokens=out,
            cost_usd=Decimal("0.020000"),
        )
    conn.commit()


def _disable_pipeline(conn: psycopg.Connection[Any], bed: dict[str, Any]) -> None:
    services.set_enabled_capabilities(
        conn,
        workspace_id=bed["workspace_id"],
        user_id=bed["user_id"],
        enabled_capabilities=["core-compliance", "team-collab"],
    )
    conn.commit()


# ---------- view ----------


def test_m18_06_brief_get_for_idea_lists_versions(db_conn: psycopg.Connection[Any]) -> None:
    """The latest brief comes with every version, newest first; a viewer may read."""
    bed = _bed(db_conn)
    opp_id = bed["opportunity"]["id"]
    args = {"workspace_id": bed["workspace_id"], "user_id": bed["viewer"]["user_id"]}
    first = services.get_brief_for_idea(db_conn, opportunity_id=opp_id, **args)
    assert (first["brief"]["version"], first["draft_id"]) == (1, bed["draft_id"])
    _run(db_conn, bed, research_depth="deep")

    out = services.get_brief_for_idea(
        db_conn,
        workspace_id=bed["workspace_id"],
        opportunity_id=opp_id,
        user_id=bed["viewer"]["user_id"],
    )

    assert out["brief"]["version"] == 2
    assert out["brief"]["payload"]["research_depth"] == "deep"
    assert [v["version"] for v in out["versions"]] == [2, 1]
    assert out["versions"][1]["id"] == bed["brief_row"]["id"]
    assert out["draft_id"] is None  # the draft was written from version 1


def test_m18_06_brief_get_for_idea_denials(db_conn: psycopg.Connection[Any]) -> None:
    """No brief, another workspace's idea and a non-member are all refused."""
    bed, other = _bed(db_conn), _bed(db_conn)
    args = {"workspace_id": bed["workspace_id"], "user_id": bed["viewer"]["user_id"]}
    with pytest.raises(LookupError):
        services.get_brief_for_idea(db_conn, opportunity_id=uuid.uuid4(), **args)
    with pytest.raises(LookupError):
        services.get_brief_for_idea(db_conn, opportunity_id=other["opportunity"]["id"], **args)
    with pytest.raises(PermissionError):
        services.get_brief_for_idea(
            db_conn,
            workspace_id=bed["workspace_id"],
            opportunity_id=bed["opportunity"]["id"],
            user_id=other["editor"]["user_id"],
        )


# ---------- preview ----------


def test_m18_06_brief_preview_revise_carries_notes(db_conn: psycopg.Connection[Any]) -> None:
    """The prompt is the brief template plus input with the notes; a preview spends nothing."""
    bed = _bed(db_conn)
    ws_id = bed["workspace_id"]
    before = (_count(db_conn, "usage_ledger", ws_id), _count(db_conn, "briefs", ws_id))

    out = _preview(db_conn, bed, kind="revise_brief", instructions=NOTES)

    assert (out["kind"], out["template_id"]) == ("revise_brief", "brief")
    assert out["input"]["revision_findings"] == [NOTES]
    assert "\n\nInput:\n" in out["prompt_text"]
    assert NOTES in out["prompt_text"]
    assert out["output_schema"]["title"] == "EditorialBrief"
    assert out["search_costs_included"] is False
    assert set(out["budget"]) == {"monthly_cap_usd", "monthly_spend_usd", "monthly_remaining_usd"}
    assert (_count(db_conn, "usage_ledger", ws_id), _count(db_conn, "briefs", ws_id)) == before


def test_m18_06_brief_preview_regenerate_carries_depth(db_conn: psycopg.Connection[Any]) -> None:
    bed = _bed(db_conn)
    out = _preview(db_conn, bed, research_depth="deep")
    assert out["research_depth"] == "deep"
    assert out["input"]["revision_findings"] == []
    assert _preview(db_conn, bed)["research_depth"] is None


def test_m18_06_brief_estimate_uses_median_output_tokens(
    db_conn: psycopg.Connection[Any],
) -> None:
    """Output tokens = median of earlier `brief` rows; the rate comes from the same stage."""
    bed = _bed(db_conn)
    _paid_rows(db_conn, bed["workspace_id"], "brief", (100, 300, 200))

    est = _preview(db_conn, bed)["estimate"]

    assert (est["status"], est["tokens_out"], est["calls"]) == ("estimated", 200, 3)
    rate = Decimal("0.06") / Decimal(3 * 1000 + 600)  # 3 rows, US$ 0.02 each, 3,600 tokens
    expected = (Decimal(est["tokens_in"] + 200) * rate).quantize(Decimal("0.000001"))
    assert Decimal(est["cost_usd"]) == expected


def test_m18_06_brief_estimate_without_history(db_conn: psycopg.Connection[Any]) -> None:
    """No earlier brief rows: the stored brief sets the output size and the cost is unknown."""
    bed = _bed(db_conn)
    stored = json.dumps(bed["brief_row"]["payload"], ensure_ascii=False)

    est = _preview(db_conn, bed)["estimate"]

    assert est["status"] == "unknown"
    assert est["tokens_out"] == math.ceil(Decimal(math.ceil(len(stored) / 4)) * Decimal("1.1"))


def test_m18_06_brief_prompt_needs_the_idea_and_brand(db_conn: psycopg.Connection[Any]) -> None:
    """A brief row read against a workspace that does not hold its idea is refused."""
    from engine.strategy.brief import build_brief_action_prompt

    bed, other = _bed(db_conn), _bed(db_conn)
    with pytest.raises(ValueError, match="brand profile"):
        build_brief_action_prompt(
            db_conn,
            workspace_id=other["workspace_id"],
            brief_row=bed["brief_row"],
            revision_findings=[],
        )


def test_m18_06_brief_preview_is_labelled_an_estimate(db_conn: psycopg.Connection[Any]) -> None:
    """The prompt is built from cited documents only, so the preview says it is an estimate."""
    assert _preview(db_conn, _bed(db_conn))["prompt_is_estimate"] is True


def test_m18_06_brief_draft_ref(db_conn: psycopg.Connection[Any]) -> None:
    """The draft names its brief and idea; a stranger and a missing draft are refused."""
    bed = _bed(db_conn)
    args = {"workspace_id": bed["workspace_id"], "user_id": bed["viewer"]["user_id"]}
    ref = services.get_draft_brief_ref(db_conn, draft_id=bed["draft_id"], **args)
    assert ref == {"id": bed["brief_row"]["id"], "opportunity_id": bed["opportunity"]["id"]}
    with pytest.raises(LookupError):
        services.get_draft_brief_ref(db_conn, draft_id=uuid.uuid4(), **args)
    with pytest.raises(PermissionError):
        services.get_draft_brief_ref(
            db_conn,
            workspace_id=bed["workspace_id"],
            draft_id=bed["draft_id"],
            user_id=uuid.uuid4(),
        )


# ---------- run ----------


def test_m18_06_brief_regenerate_adds_version(db_conn: psycopg.Connection[Any]) -> None:
    """Regenerate at a depth adds version 2 for the same idea and keeps version 1."""
    bed = _bed(db_conn)
    ws_id = bed["workspace_id"]

    out = _run(db_conn, bed, research_depth="deep")

    assert (out["kind"], out["target"]) == ("regenerate_brief", "integrated")
    assert out["brief"]["version"] == 2
    assert out["brief"]["research_depth"] == "deep"
    assert out["estimate"]["status"] == "unknown"
    assert _count(db_conn, "briefs", ws_id) == 2
    old = db.get_brief(db_conn, workspace_id=ws_id, brief_id=bed["brief_row"]["id"])
    assert old is not None
    assert old["version"] == 1
    event = db.list_events(db_conn, workspace_id=ws_id, event_type="brief.created")[0]
    assert event["actor_user_id"] == bed["editor"]["user_id"]


def test_m18_06_brief_revise_sends_notes_to_the_llm(db_conn: psycopg.Connection[Any]) -> None:
    bed = _bed(db_conn)
    fake = _RecordingLLM()

    out = _run(db_conn, bed, kind="revise_brief", instructions=NOTES, llm_adapter=fake)

    assert out["brief"]["version"] == 2
    assert NOTES in fake.prompts[-1]


@pytest.mark.parametrize(
    ("kwargs", "match"),
    [
        ({"kind": "revise_brief"}, "notes"),
        ({"kind": "revise_brief", "instructions": "  "}, "notes"),
        ({"kind": "regenerate_brief", "instructions": NOTES}, "revise_brief"),
        ({"kind": "revise_brief", "instructions": NOTES, "research_depth": "deep"}, "regenerate"),
        ({"kind": "regenerate_brief", "research_depth": "extreme"}, "depth"),
        ({"kind": "improve"}, "build_ai_action"),
        ({"kind": "sing"}, "regenerate_brief"),
    ],
)
def test_m18_06_brief_refuses_before_any_call(
    db_conn: psycopg.Connection[Any], kwargs: dict[str, Any], match: str
) -> None:
    """Input the run could not use is refused before the LLM, the ledger and the brief table."""
    bed = _bed(db_conn)
    ws_id = bed["workspace_id"]
    before = (_count(db_conn, "usage_ledger", ws_id), _count(db_conn, "briefs", ws_id))

    with pytest.raises(ValueError, match=match):
        _run(db_conn, bed, llm_adapter=_NoCallLLM(), **kwargs)
    with pytest.raises(ValueError, match=match):
        _preview(db_conn, bed, **kwargs)

    assert (_count(db_conn, "usage_ledger", ws_id), _count(db_conn, "briefs", ws_id)) == before


def test_m18_06_brief_only_integrated_runs(db_conn: psycopg.Connection[Any]) -> None:
    bed = _bed(db_conn)
    for target in ("chat", "local"):
        with pytest.raises(ValueError, match="integrated"):
            _run(db_conn, bed, target=target, llm_adapter=_NoCallLLM())
    assert _count(db_conn, "briefs", bed["workspace_id"]) == 1


def test_m18_06_brief_unknown_cost_needs_confirmation(db_conn: psycopg.Connection[Any]) -> None:
    bed = _bed(db_conn)
    with pytest.raises(ValueError, match="confirm_unknown_cost"):
        _run(db_conn, bed, confirm_unknown_cost=False, llm_adapter=_NoCallLLM())
    assert _count(db_conn, "briefs", bed["workspace_id"]) == 1


def test_m18_06_brief_projected_check_blocks_near_cap(db_conn: psycopg.Connection[Any]) -> None:
    """Month spend + 1.5 x the estimate at the cap refuses before any call."""
    bed = _bed(db_conn)
    ws_id = bed["workspace_id"]
    _paid_rows(db_conn, ws_id, "brief", (100, 300, 200))
    estimate = Decimal(_preview(db_conn, bed)["estimate"]["cost_usd"])
    spent = db.get_monthly_spend(db_conn, workspace_id=ws_id)
    db.record_usage(
        db_conn,
        workspace_id=ws_id,
        stage="research",
        kind="llm",
        vendor="openrouter",
        cost_usd=Decimal("100.00") - spent - estimate * Decimal("1.4"),
    )
    db_conn.commit()
    rows = _count(db_conn, "usage_ledger", ws_id)

    with pytest.raises(budget.MonthlyCapReached):
        _run(db_conn, bed, confirm_unknown_cost=False, llm_adapter=_NoCallLLM())

    assert _count(db_conn, "usage_ledger", ws_id) == rows


def test_m18_06_brief_only_the_latest_version_runs(db_conn: psycopg.Connection[Any]) -> None:
    """A version that a newer one replaced cannot be regenerated or revised."""
    bed = _bed(db_conn)
    _run(db_conn, bed)
    ws_id = bed["workspace_id"]
    before = _count(db_conn, "briefs", ws_id)

    with pytest.raises(ValueError, match="latest"):
        _run(db_conn, bed, llm_adapter=_NoCallLLM())
    with pytest.raises(ValueError, match="latest"):
        _preview(db_conn, bed)

    assert _count(db_conn, "briefs", ws_id) == before


def test_m18_06_brief_idea_must_stay_approved(db_conn: psycopg.Connection[Any]) -> None:
    bed = _bed(db_conn)
    with db_conn.cursor() as cur:
        cur.execute(
            "UPDATE opportunities SET status = 'rejected' WHERE workspace_id = %s",
            (bed["workspace_id"],),
        )
    db_conn.commit()
    with pytest.raises(ValueError, match="approved"):
        _run(db_conn, bed, llm_adapter=_NoCallLLM())
    assert _count(db_conn, "briefs", bed["workspace_id"]) == 1


def test_m18_06_brief_viewer_and_other_workspace(db_conn: psycopg.Connection[Any]) -> None:
    """A viewer previews but never runs; another workspace's brief is not found."""
    bed, other = _bed(db_conn), _bed(db_conn)
    viewer = {**_ids(bed), "user_id": bed["viewer"]["user_id"]}
    assert services.build_brief_ai_action(db_conn, kind="regenerate_brief", **viewer)["input"]
    with pytest.raises(PermissionError):
        services.run_brief_ai_action(
            db_conn,
            kind="regenerate_brief",
            target="integrated",
            confirm_unknown_cost=True,
            llm_adapter=_NoCallLLM(),
            **viewer,
        )
    foreign = {**_ids(bed), "brief_id": other["brief_row"]["id"]}
    with pytest.raises(LookupError):
        services.build_brief_ai_action(db_conn, kind="regenerate_brief", **foreign)
    with pytest.raises(LookupError):
        services.run_brief_ai_action(
            db_conn,
            kind="regenerate_brief",
            target="integrated",
            confirm_unknown_cost=True,
            llm_adapter=_NoCallLLM(),
            **foreign,
        )
    assert _count(db_conn, "briefs", bed["workspace_id"]) == 1


def test_m18_06_brief_actions_need_editorial_pipeline(db_conn: psycopg.Connection[Any]) -> None:
    """With the capability off every brief service fails before a call or a write."""
    bed = _bed(db_conn)
    _disable_pipeline(db_conn, bed)
    ids = _ids(bed)
    with pytest.raises(services.CapabilityDisabled):
        services.get_brief_for_idea(
            db_conn,
            workspace_id=ids["workspace_id"],
            opportunity_id=bed["opportunity"]["id"],
            user_id=ids["user_id"],
        )
    with pytest.raises(services.CapabilityDisabled):
        _preview(db_conn, bed)
    with pytest.raises(services.CapabilityDisabled):
        _run(db_conn, bed, llm_adapter=_NoCallLLM())
    with pytest.raises(services.CapabilityDisabled):
        services.preview_write_draft(db_conn, **ids)
    with pytest.raises(services.CapabilityDisabled):
        services.write_brief_draft(db_conn, llm_adapter=_NoCallLLM(), **ids)
    with pytest.raises(services.CapabilityDisabled):
        services.get_or_create_mcp_brief(
            db_conn,
            workspace_id=ids["workspace_id"],
            opportunity_id=bed["opportunity"]["id"],
            user_id=ids["user_id"],
            force_regenerate=True,
            offline=True,
        )
    assert _count(db_conn, "briefs", bed["workspace_id"]) == 1


# ---------- write a draft ----------


def test_m18_06_brief_write_preview_and_run(db_conn: psycopg.Connection[Any]) -> None:
    """Preview shows the write estimate; the run adds one draft for the latest brief."""
    bed = _bed(db_conn)
    ws_id = bed["workspace_id"]
    ids = _ids(bed)
    _paid_rows(db_conn, ws_id, "write", (2000, 3000))

    preview = services.preview_write_draft(db_conn, **ids)

    assert preview["version"] == 1
    assert preview["estimate"]["status"] == "estimated"
    assert preview["estimate"]["tokens_out"] == 2500
    assert preview["budget"]["monthly_cap_usd"] == "100.00"
    drafts = _count(db_conn, "drafts", ws_id)

    out = services.write_brief_draft(
        db_conn, confirm_unknown_cost=False, llm_adapter=FakeLLM(), offline=True, **ids
    )

    assert out["draft"]["brief_id"] == bed["brief_row"]["id"]
    assert _count(db_conn, "drafts", ws_id) == drafts + 1


def test_m18_06_brief_write_estimate_without_history(db_conn: psycopg.Connection[Any]) -> None:
    est = services.preview_write_draft(db_conn, **_ids(_bed(db_conn)))["estimate"]
    assert (est["status"], est["tokens_out"]) == ("unknown", 2400)


def test_m18_06_brief_write_refusals(db_conn: psycopg.Connection[Any]) -> None:
    """Unconfirmed unknown cost, a replaced version, a viewer and a foreign brief all stop."""
    bed, other = _bed(db_conn), _bed(db_conn)
    ids = _ids(bed)
    drafts = _count(db_conn, "drafts", bed["workspace_id"])
    with pytest.raises(ValueError, match="confirm_unknown_cost"):
        services.write_brief_draft(db_conn, llm_adapter=_NoCallLLM(), **ids)
    with pytest.raises(PermissionError):
        services.write_brief_draft(
            db_conn,
            confirm_unknown_cost=True,
            llm_adapter=_NoCallLLM(),
            **{**ids, "user_id": bed["viewer"]["user_id"]},
        )
    with pytest.raises(LookupError):
        services.write_brief_draft(
            db_conn,
            confirm_unknown_cost=True,
            llm_adapter=_NoCallLLM(),
            **{**ids, "brief_id": other["brief_row"]["id"]},
        )
    with pytest.raises(LookupError):
        services.preview_write_draft(db_conn, **{**ids, "brief_id": other["brief_row"]["id"]})
    _run(db_conn, bed)
    with pytest.raises(ValueError, match="latest"):
        services.write_brief_draft(
            db_conn, confirm_unknown_cost=True, llm_adapter=_NoCallLLM(), **ids
        )
    with pytest.raises(ValueError, match="latest"):
        services.preview_write_draft(db_conn, **ids)
    assert _count(db_conn, "drafts", bed["workspace_id"]) == drafts


def test_m18_06_brief_write_checks_the_monthly_cap(db_conn: psycopg.Connection[Any]) -> None:
    bed = _bed(db_conn)
    ws_id = bed["workspace_id"]
    _paid_rows(db_conn, ws_id, "write", (2000,))
    spent = db.get_monthly_spend(db_conn, workspace_id=ws_id)
    db.record_usage(
        db_conn,
        workspace_id=ws_id,
        stage="research",
        kind="llm",
        vendor="openrouter",
        cost_usd=Decimal("100.00") - spent,
    )
    db_conn.commit()
    with pytest.raises(budget.MonthlyCapReached):
        services.write_brief_draft(db_conn, llm_adapter=_NoCallLLM(), **_ids(bed))


def test_m18_06_brief_write_stops_at_the_revision_limit(
    db_conn: psycopg.Connection[Any],
) -> None:
    """Each write is a draft revision; the third extra one is refused with a plain reason."""
    bed = _bed(db_conn)
    ids = _ids(bed)
    for _ in range(2):
        services.write_brief_draft(
            db_conn, confirm_unknown_cost=True, llm_adapter=FakeLLM(), offline=True, **ids
        )
    drafts = _count(db_conn, "drafts", bed["workspace_id"])

    with pytest.raises(ValueError, match="draft versions"):
        services.preview_write_draft(db_conn, **ids)
    with pytest.raises(ValueError, match="draft versions"):
        services.write_brief_draft(
            db_conn, confirm_unknown_cost=True, llm_adapter=_NoCallLLM(), **ids
        )

    assert _count(db_conn, "drafts", bed["workspace_id"]) == drafts


def _cap_the_run_between(
    db_conn: psycopg.Connection[Any], bed: dict[str, Any], estimate: Decimal
) -> None:
    """Run cap above spend + 1 x estimate and below spend + 1.5 x estimate."""
    ws_id = bed["workspace_id"]
    with db_conn.cursor() as cur:
        cur.execute(
            "UPDATE usage_ledger SET run_id = (SELECT id FROM runs WHERE workspace_id = %s)"
            " WHERE workspace_id = %s",
            (ws_id, ws_id),
        )
        cur.execute(
            "SELECT COALESCE(SUM(cost_usd), 0) FROM usage_ledger WHERE workspace_id = %s", (ws_id,)
        )
        row = cur.fetchone()
        assert row is not None
        cap = Decimal(row[0]) + estimate * Decimal("1.25")
        cur.execute("UPDATE runs SET run_cap_usd = %s WHERE workspace_id = %s", (cap, ws_id))
    db_conn.commit()


def _run_state(db_conn: psycopg.Connection[Any], bed: dict[str, Any]) -> tuple[Any, Any]:
    with db_conn.cursor() as cur:
        cur.execute(
            "SELECT status, blocked_reason FROM runs WHERE workspace_id = %s",
            (bed["workspace_id"],),
        )
        row = cur.fetchone()
    assert row is not None
    return row[0], row[1]


def test_m18_06_brief_run_obeys_the_run_cap_of_the_idea(
    db_conn: psycopg.Connection[Any],
) -> None:
    """Spend + 1 x estimate fits the run cap, spend + 1.5 x estimate does not: refused."""
    bed = _bed(db_conn)
    ws_id = bed["workspace_id"]
    _paid_rows(db_conn, ws_id, "brief", (100, 300, 200))
    estimate = Decimal(_preview(db_conn, bed)["estimate"]["cost_usd"])
    _cap_the_run_between(db_conn, bed, estimate)
    briefs, state = _count(db_conn, "briefs", ws_id), _run_state(db_conn, bed)

    with pytest.raises(budget.BudgetCapReached):
        _run(db_conn, bed, llm_adapter=_NoCallLLM())

    assert _count(db_conn, "briefs", ws_id) == briefs
    assert _run_state(db_conn, bed) == state
    assert state[1] is None


def test_m18_06_brief_write_obeys_the_run_cap_of_the_idea(
    db_conn: psycopg.Connection[Any],
) -> None:
    bed = _bed(db_conn)
    ws_id = bed["workspace_id"]
    _paid_rows(db_conn, ws_id, "write", (2000, 3000))
    estimate = Decimal(services.preview_write_draft(db_conn, **_ids(bed))["estimate"]["cost_usd"])
    assert estimate > 0
    _cap_the_run_between(db_conn, bed, estimate)
    drafts, state = _count(db_conn, "drafts", ws_id), _run_state(db_conn, bed)

    with pytest.raises(budget.BudgetCapReached):
        services.write_brief_draft(
            db_conn, confirm_unknown_cost=True, llm_adapter=_NoCallLLM(), **_ids(bed)
        )

    assert _count(db_conn, "drafts", ws_id) == drafts
    assert _run_state(db_conn, bed) == state
    assert state[1] is None


# ---------- routes ----------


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


def test_m18_06_brief_routes(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    """View, preview, regenerate, revise and write over /api/v1 with CSRF and plain errors."""
    from engine.api.app import create_api_app

    bed = _route_bed(db_conn)
    ws_id, opp_id = str(bed["workspace_id"]), bed["opportunity"]["id"]
    brief_id = str(bed["brief_row"]["id"])
    monkeypatch.setenv("APP_ENV", "test")
    body = {"workspace_id": ws_id, "kind": "regenerate_brief", "research_depth": "deep"}
    run = {**body, "target": "integrated", "confirm_unknown_cost": True}

    with TestClient(create_api_app()) as client:
        hdrs = _login(client, bed["editor"]["email"])
        view = client.get(f"/api/v1/ideas/{opp_id}/brief", params={"workspace_id": ws_id})
        missing = client.get(f"/api/v1/ideas/{uuid.uuid4()}/brief", params={"workspace_id": ws_id})
        preview = client.post(
            f"/api/v1/briefs/{brief_id}/ai-actions/preview", headers=hdrs, json=body
        )
        no_csrf = client.post(f"/api/v1/briefs/{brief_id}/ai-actions", json=run)
        unconfirmed = client.post(
            f"/api/v1/briefs/{brief_id}/ai-actions",
            headers=hdrs,
            json={**run, "confirm_unknown_cost": False},
        )
        draft_kind = client.post(
            f"/api/v1/briefs/{brief_id}/ai-actions", headers=hdrs, json={**run, "kind": "improve"}
        )
        chat = client.post(
            f"/api/v1/briefs/{brief_id}/ai-actions", headers=hdrs, json={**run, "target": "chat"}
        )
        ran = client.post(f"/api/v1/briefs/{brief_id}/ai-actions", headers=hdrs, json=run)
        write_preview = client.post(
            f"/api/v1/briefs/{ran.json()['brief']['id']}/write",
            headers=hdrs,
            json={"workspace_id": ws_id, "preview": True},
        )
        stale_write = client.post(
            f"/api/v1/briefs/{brief_id}/write",
            headers=hdrs,
            json={"workspace_id": ws_id, "confirm_unknown_cost": True},
        )

    assert view.status_code == 200
    assert view.json()["brief"]["version"] == 1
    assert missing.status_code == 404
    assert preview.status_code == 200
    assert preview.json()["research_depth"] == "deep"
    assert no_csrf.status_code == 403
    assert unconfirmed.status_code == 400
    assert "confirm_unknown_cost" in unconfirmed.json()["user_message"]
    assert (draft_kind.status_code, chat.status_code) == (422, 422)
    assert ran.status_code == 200
    assert ran.json()["brief"]["version"] == 2
    assert write_preview.status_code == 200
    assert write_preview.json()["version"] == 2
    assert stale_write.status_code == 400


def test_m18_06_brief_write_route_and_roles(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    """An editor writes through the route; a viewer previews but is refused the write."""
    from engine.api.app import create_api_app

    bed = _route_bed(db_conn)
    ws_id, brief_id = str(bed["workspace_id"]), str(bed["brief_row"]["id"])
    monkeypatch.setenv("APP_ENV", "test")
    drafts = _count(db_conn, "drafts", bed["workspace_id"])
    url = f"/api/v1/briefs/{brief_id}/write"

    with TestClient(create_api_app()) as client:
        viewer = _login(client, bed["viewer"]["email"])
        seen = client.post(url, headers=viewer, json={"workspace_id": ws_id, "preview": True})
        refused = client.post(
            url, headers=viewer, json={"workspace_id": ws_id, "confirm_unknown_cost": True}
        )
        viewer_run = client.post(
            f"/api/v1/briefs/{brief_id}/ai-actions",
            headers=viewer,
            json={
                "workspace_id": ws_id,
                "kind": "regenerate_brief",
                "target": "integrated",
                "confirm_unknown_cost": True,
            },
        )
        editor = _login(client, bed["editor"]["email"])
        wrote = client.post(
            url, headers=editor, json={"workspace_id": ws_id, "confirm_unknown_cost": True}
        )

    assert seen.status_code == 200
    assert (refused.status_code, viewer_run.status_code) == (403, 403)
    assert wrote.status_code == 200
    assert wrote.json()["draft"]["brief_id"] == brief_id
    assert _count(db_conn, "drafts", bed["workspace_id"]) == drafts + 1


def test_m18_06_brief_routes_need_editorial_pipeline(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    from engine.api.app import create_api_app

    bed = _route_bed(db_conn)
    _disable_pipeline(db_conn, bed)
    ws_id, brief_id = str(bed["workspace_id"]), str(bed["brief_row"]["id"])
    monkeypatch.setenv("APP_ENV", "test")

    with TestClient(create_api_app()) as client:
        hdrs = _login(client, bed["editor"]["email"])
        view = client.get(
            f"/api/v1/ideas/{bed['opportunity']['id']}/brief", params={"workspace_id": ws_id}
        )
        preview = client.post(
            f"/api/v1/briefs/{brief_id}/ai-actions/preview",
            headers=hdrs,
            json={"workspace_id": ws_id, "kind": "regenerate_brief"},
        )
        write = client.post(
            f"/api/v1/briefs/{brief_id}/write",
            headers=hdrs,
            json={"workspace_id": ws_id, "preview": True},
        )

    for resp in (view, preview, write):
        assert resp.status_code == 403
        assert resp.json()["code"] == "CAPABILITY_DISABLED"


def test_m18_06_brief_draft_studio_names_its_brief(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    """GET /drafts/{id} tells Studio which brief and idea the draft came from."""
    from engine.api.app import create_api_app

    bed = _route_bed(db_conn)
    monkeypatch.setenv("APP_ENV", "test")
    with TestClient(create_api_app()) as client:
        _login(client, bed["viewer"]["email"])
        out = client.get(
            f"/api/v1/drafts/{bed['draft_id']}", params={"workspace_id": str(bed["workspace_id"])}
        ).json()

    assert out["brief"] == {
        "id": str(bed["brief_row"]["id"]),
        "opportunity_id": str(bed["opportunity"]["id"]),
    }


# ---------- CLI ----------


def test_m18_06_brief_cli_force_regenerates() -> None:
    """`brief --force` sends force_regenerate; without it the stored brief is reused."""
    ws, owner, topic = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    with (
        patch.object(cli, "_resolve_workspace_and_owner", return_value=(ws, owner)),
        patch.object(
            services, "get_or_create_mcp_brief", return_value={"id": "b", "version": 2}
        ) as m,
    ):
        assert cli.main(["brief", "--workspace", "acme", "--topic-id", str(topic), "--force"]) == 0
        assert m.call_args.kwargs["force_regenerate"] is True
        assert cli.main(["brief", "--workspace", "acme", "--topic-id", str(topic)]) == 0
        assert m.call_args.kwargs["force_regenerate"] is False
