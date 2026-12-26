"""#329: a stored brief with an unknown format is repaired from every surface."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import psycopg
import pytest
from starlette.testclient import TestClient

from engine import cli, db, services
from engine.api.app import create_api_app
from engine.mcp.server import create_mcp_server
from tests.test_m18_06_ai_actions import _login
from tests.test_m18_06_brief import _route_bed, _run
from tests.test_mcp_research_gate1 import _call_mcp_tool

REFUSAL = "Unknown format_slug 'blogg'; known formats: blog, blog-long, blog-short"
KEEPS = " This draft keeps its old brief."
STUDIO_REPAIR = (
    "Open the Brief tab of the draft, choose a format and click Regenerate. Then click Write draft."
)
STUDIO_DRAFT_REPAIR = (
    "Open the Brief tab of the draft, choose a format and click Regenerate. "
    "Then click Write draft: this draft keeps its old brief."
)
STUDIO_REPAIRED = (
    "Open the Brief tab of the draft and click Write draft to write a new draft from the new brief."
)


def _cli_repair(bed: dict[str, Any]) -> str:
    return (
        ". Make a new brief: `macy brief --workspace <workspace> "
        f"--topic-id {bed['opportunity']['id']} --force --format-slug <slug>`. "
        "Then write a new draft from it: "
        "`macy write --workspace <workspace> --brief-id <new brief id>`."
    )


def _mcp_repair(bed: dict[str, Any]) -> str:
    return (
        ". Make a new brief: call `macy_get_editorial_brief` with "
        f"`opportunity_id={bed['opportunity']['id']}`, `force_regenerate=true` and a known "
        "`format_slug`. Then write a new draft from it with `macy_generate_draft`."
    )


def _mcp(bed: dict[str, Any], tool: str, **args: Any) -> str:
    out = _call_mcp_tool(
        create_mcp_server(mock=False, allow_owner_fallback=True, env={"APP_ENV": "development"}),
        tool,
        {
            "workspace_id": str(bed["workspace_id"]),
            "actor_email": bed["editor"]["email"],
            "offline": True,
            **args,
        },
    )
    return str(out["message"])


def _editable_draft(conn: psycopg.Connection[Any], bed: dict[str, Any]) -> None:
    conn.execute("UPDATE drafts SET status = 'draft' WHERE id = %s", (bed["draft_id"],))
    conn.commit()


def _unknown_format_bed(conn: psycopg.Connection[Any]) -> dict[str, Any]:
    bed = _route_bed(conn)
    _store_format(conn, bed, "blogg")
    return bed


@pytest.fixture
def api_bed(db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    """A brief with an unknown format, ready for requests over the API."""
    monkeypatch.setenv("APP_ENV", "test")
    return _unknown_format_bed(db_conn)


def _store_format(conn: psycopg.Connection[Any], bed: dict[str, Any], slug: str) -> None:
    conn.execute(
        "UPDATE briefs SET payload = jsonb_set(payload, '{format}', to_jsonb(%s::text)) "
        "WHERE id = %s",
        (slug, bed["brief_row"]["id"]),
    )
    conn.commit()


def _latest(conn: psycopg.Connection[Any], bed: dict[str, Any]) -> tuple[int, str]:
    row = db.get_latest_brief_for_opportunity(
        conn, workspace_id=bed["workspace_id"], opportunity_id=bed["opportunity"]["id"]
    )
    assert row is not None
    return int(row["version"]), str(row["payload"]["format"])


@pytest.mark.parametrize(
    "command",
    [
        ["write", "--brief-id", "brief"],
        ["evaluate", "--draft-id", "draft"],
        ["import-draft", "--brief-id", "brief"],
    ],
    ids=["write", "evaluate", "import"],
)
def test_cli_refusal_names_the_cli_repair(
    db_conn: psycopg.Connection[Any],
    capsys: pytest.CaptureFixture[str],
    command: list[str],
    tmp_path: Path,
) -> None:
    bed = _unknown_format_bed(db_conn)
    _editable_draft(db_conn, bed)
    ids = {"brief": str(bed["brief_row"]["id"]), "draft": str(bed["draft_id"])}
    name, flag, key = command

    argv = [name, "--workspace", str(bed["workspace_id"]), flag, ids[key], "--offline"]
    if name == "import-draft":
        (tmp_path / "draft.md").write_text("# T\n\nBody.", encoding="utf-8")
        argv += ["--file", str(tmp_path / "draft.md")]

    code = cli.main(argv)

    err = capsys.readouterr().err
    assert code == 1
    keeps = KEEPS if name == "evaluate" else ""
    assert err.strip().endswith(f"Error: {REFUSAL}{_cli_repair(bed)}{keeps}")


@pytest.mark.parametrize("tool", ["macy_generate_draft", "macy_evaluate_draft"])
def test_mcp_refusal_names_the_mcp_repair(db_conn: psycopg.Connection[Any], tool: str) -> None:
    bed = _unknown_format_bed(db_conn)
    _editable_draft(db_conn, bed)
    evaluate = tool == "macy_evaluate_draft"
    target = (
        {"draft_id": str(bed["draft_id"])}
        if evaluate
        else {"brief_id": str(bed["brief_row"]["id"])}
    )

    message = _mcp(bed, tool, **target)

    assert message == f"{REFUSAL}{_mcp_repair(bed)}{KEEPS if evaluate else ''}"


def test_api_refusal_names_the_studio_repair(
    db_conn: psycopg.Connection[Any], api_bed: dict[str, Any]
) -> None:
    bed = api_bed
    _editable_draft(db_conn, bed)
    ws, url = str(bed["workspace_id"]), f"/api/v1/briefs/{bed['brief_row']['id']}"
    revise = {"workspace_id": ws, "kind": "revise_brief", "instructions": "shorter"}
    run = {**revise, "target": "integrated", "confirm_unknown_cost": True}

    with TestClient(create_api_app()) as client:
        hdrs = _login(client, bed["editor"]["email"])
        refusals = [
            client.post(f"{url}/ai-actions/preview", headers=hdrs, json=revise),
            client.post(f"{url}/ai-actions", headers=hdrs, json=run),
            client.post(f"{url}/write", headers=hdrs, json={"workspace_id": ws, "preview": True}),
            client.post(
                f"{url}/write",
                headers=hdrs,
                json={"workspace_id": ws, "confirm_unknown_cost": True},
            ),
        ]
        check = client.post(
            f"/api/v1/drafts/{bed['draft_id']}/check", headers=hdrs, json={"workspace_id": ws}
        )

    for resp, hint in [*((r, STUDIO_REPAIR) for r in refusals), (check, STUDIO_DRAFT_REPAIR)]:
        assert resp.status_code == 400
        assert resp.json() == {
            "code": "BRIEF_FORMAT_UNKNOWN",
            "user_message": REFUSAL,
            "recovery_hint": hint,
        }
    assert _latest(db_conn, bed) == (1, "blogg")


def test_old_draft_of_a_repaired_brief_asks_only_for_a_new_draft(
    db_conn: psycopg.Connection[Any],
    api_bed: dict[str, Any],
    capsys: pytest.CaptureFixture[str],
) -> None:
    bed = api_bed
    _editable_draft(db_conn, bed)
    new = _run(db_conn, bed, format_slug="blog-short")["brief"]["id"]
    ws, draft = str(bed["workspace_id"]), str(bed["draft_id"])

    code = cli.main(["evaluate", "--workspace", ws, "--draft-id", draft, "--offline"])
    err = capsys.readouterr().err
    message = _mcp(bed, "macy_evaluate_draft", draft_id=draft)
    with TestClient(create_api_app()) as client:
        hdrs = _login(client, bed["editor"]["email"])
        check = client.post(
            f"/api/v1/drafts/{draft}/check", headers=hdrs, json={"workspace_id": ws}
        )

    assert code == 1
    assert err.strip().endswith(
        f"Error: {REFUSAL}. Write a new draft from the new brief: "
        f"`macy write --workspace <workspace> --brief-id {new}`."
    )
    assert message == (
        f"{REFUSAL}. Write a new draft from the new brief: "
        f"call `macy_generate_draft` with `brief_id={new}`."
    )
    assert check.json() == {
        "code": "BRIEF_FORMAT_REPAIRED",
        "user_message": REFUSAL,
        "recovery_hint": STUDIO_REPAIRED,
    }


def test_api_regenerates_with_the_chosen_format(
    db_conn: psycopg.Connection[Any], api_bed: dict[str, Any]
) -> None:
    bed = api_bed
    ws, url = str(bed["workspace_id"]), f"/api/v1/briefs/{bed['brief_row']['id']}"
    view = f"/api/v1/ideas/{bed['opportunity']['id']}/brief?workspace_id={ws}"
    body = {"workspace_id": ws, "kind": "regenerate_brief", "format_slug": "blog-short"}

    with TestClient(create_api_app()) as client:
        hdrs = _login(client, bed["editor"]["email"])
        before = client.get(view).json()
        preview = client.post(f"{url}/ai-actions/preview", headers=hdrs, json=body)
        ran = client.post(
            f"{url}/ai-actions",
            headers=hdrs,
            json={**body, "target": "integrated", "confirm_unknown_cost": True},
        )
        after = client.get(view).json()
        new_id = ran.json().get("brief", {}).get("id")
        wrote = client.post(
            f"/api/v1/briefs/{new_id}/write",
            headers=hdrs,
            json={"workspace_id": ws, "confirm_unknown_cost": True},
        )

    assert before.get("format_choices") == ["blog", "blog-long", "blog-short"]
    assert (preview.status_code, ran.status_code, wrote.status_code) == (200, 200, 200)
    assert _latest(db_conn, bed) == (2, "blog-short")
    assert after.get("format_choices") == []
    assert wrote.json()["draft"]["brief_id"] == new_id


def test_known_format_offers_no_choice(db_conn: psycopg.Connection[Any]) -> None:
    bed = _route_bed(db_conn)

    out = services.get_brief_for_idea(
        db_conn,
        workspace_id=bed["workspace_id"],
        opportunity_id=bed["opportunity"]["id"],
        user_id=bed["editor"]["user_id"],
    )

    assert out.get("format_choices") == []


@pytest.mark.parametrize(
    ("extra", "refusal"),
    [
        ({"format_slug": "nope"}, "Unknown format_slug 'nope'"),
        ({"format_slug": "../blog"}, "Unknown format_slug '../blog'"),
        (
            {"kind": "revise_brief", "instructions": "shorter", "format_slug": "blog"},
            "The format goes only with regenerate_brief",
        ),
    ],
)
def test_bad_format_choice_is_refused(
    db_conn: psycopg.Connection[Any], extra: dict[str, str], refusal: str
) -> None:
    bed = _unknown_format_bed(db_conn)

    with pytest.raises(ValueError, match=refusal):
        _run(db_conn, bed, **extra)

    assert _latest(db_conn, bed) == (1, "blogg")


def test_viewer_cannot_choose_a_format(
    db_conn: psycopg.Connection[Any], api_bed: dict[str, Any]
) -> None:
    bed = api_bed
    with TestClient(create_api_app()) as client:
        hdrs = _login(client, bed["viewer"]["email"])
        resp = client.post(
            f"/api/v1/briefs/{bed['brief_row']['id']}/ai-actions",
            headers=hdrs,
            json={
                "workspace_id": str(bed["workspace_id"]),
                "kind": "regenerate_brief",
                "format_slug": "blog",
                "target": "integrated",
                "confirm_unknown_cost": True,
            },
        )

    assert resp.status_code == 403
    with pytest.raises(PermissionError):
        _run(db_conn, bed, format_slug="blog", user_id=bed["viewer"]["user_id"])
    assert _latest(db_conn, bed) == (1, "blogg")


def test_known_format_cannot_be_replaced(db_conn: psycopg.Connection[Any]) -> None:
    bed = _route_bed(db_conn)

    with pytest.raises(ValueError, match="only when the stored one is unknown"):
        _run(db_conn, bed, format_slug="blog-short")

    assert _latest(db_conn, bed) == (1, "blog")
