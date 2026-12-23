"""Red tests from the independent review of #301, #302 and #303."""

from __future__ import annotations

import uuid
from collections.abc import Callable
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

import psycopg
import pytest

from engine import config, db, scheduler, services
from tests.concurrency import make_workspace
from tests.test_evaluator import _seed_draft_bundle
from tests.test_format_slug_validation import MD, _no_side_effects, _raised


def _break_blog_pack(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Make the `blog` format pack invalid: its slug differs from its directory."""
    (tmp_path / "blog").mkdir()
    (tmp_path / "blog" / "format.yaml").write_text(
        "name: B\nslug: our-blog\nmin_words: 1\nmax_words: 9\nstructure: [intro]\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(config, "_format_search_dirs", lambda base_dir=None: [tmp_path])


def _import(ws: uuid.UUID) -> Any:
    return services.import_external_draft(
        MagicMock(), workspace_id=ws, user_id=ws, markdown_text=MD, format_slug="blog"
    )


def _adapt(ws: uuid.UUID) -> Any:
    return services.adapt_draft_for_workspace(
        MagicMock(), workspace_id=ws, user_id=ws, markdown_text=MD, format_slug="blog"
    )


@pytest.mark.parametrize(
    "call",
    [
        _import,
        _adapt,
        lambda ws: services.check_draft_stateless(markdown_text=MD, format_slug="blog"),
        lambda ws: services.adapt_draft_stateless(markdown_text=MD, format_slug="blog"),
    ],
)
def test_an_invalid_format_pack_is_refused_before_any_call_or_row(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, call: Callable[[uuid.UUID], Any]
) -> None:
    _break_blog_pack(monkeypatch, tmp_path)
    hits, ctx = _no_side_effects()
    with ctx:
        err = _raised(lambda: call(uuid.uuid4()))
    assert isinstance(err, ValueError), err
    assert "blog" in str(err)
    assert hits == []


def test_an_invalid_format_pack_leaves_the_draft_status(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    ctx = _seed_draft_bundle(db_conn)
    _break_blog_pack(monkeypatch, tmp_path)

    err = _raised(
        lambda: services.evaluate_and_route_draft(
            db_conn,
            workspace_id=ctx["workspace_id"],
            draft_id=ctx["draft_row"]["id"],
            user_id=ctx["user_id"],
            offline=True,
        )
    )

    stored = db_conn.execute(
        "SELECT status FROM drafts WHERE id = %s", (ctx["draft_row"]["id"],)
    ).fetchone()
    assert isinstance(err, ValueError), err
    assert stored is not None
    assert stored[0] == "draft"


def test_a_banned_phrase_in_alt_text_goes_to_the_person_without_a_rewrite(
    db_conn: psycopg.Connection[Any],
) -> None:
    ctx = _seed_draft_bundle(db_conn)
    db_conn.execute(
        """
        UPDATE drafts SET payload = jsonb_set(payload, '{image_slots}', jsonb_build_array(
          jsonb_build_object('id', 'hero', 'purpose', 'hero', 'prompt', 'p',
                             'alt_text', 'zzbanned picture')))
        WHERE id = %s
        """,
        (ctx["draft_row"]["id"],),
    )
    db_conn.execute(
        """
        UPDATE brand_profiles SET payload = jsonb_set(
          payload, '{prohibited_phrases}', '["zzbanned"]'::jsonb)
        WHERE workspace_id = %s
        """,
        (ctx["workspace_id"],),
    )

    outcome = services.evaluate_and_route_draft(
        db_conn,
        workspace_id=ctx["workspace_id"],
        draft_id=ctx["draft_row"]["id"],
        user_id=ctx["user_id"],
        offline=True,
    )

    assert outcome["final_draft_id"] == ctx["draft_row"]["id"]
    assert outcome["surfaced_to_owner"] is True
    assert "image_alt:hero" in str(outcome["quality_report"]["checks"])
    (event,) = db.list_events(
        db_conn, workspace_id=ctx["workspace_id"], event_type="draft.awaiting_approval"
    )
    assert event["payload"]["surfaced_after_max_revisions"] is False


def test_an_industry_pack_that_cannot_be_read_does_not_block_the_version(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    pack = f"empty-{uuid.uuid4().hex[:8]}"
    folder = tmp_path / "industries" / pack
    folder.mkdir(parents=True)
    (folder / "profile.yaml").write_text(
        f"name: E\nslug: {pack}\nmarket: BR\nlocales: [pt-BR]\ndescription: d\n",
        encoding="utf-8",
    )
    (folder / "sources.yaml").write_text("sources:\n", encoding="utf-8")
    ws, _ = make_workspace(db_conn, "i303-empty")
    db_conn.execute("UPDATE workspaces SET industry_pack = %s WHERE id = %s", (pack, ws))
    db.set_workspace_config_key(
        db_conn, workspace_id=ws, key="industry_pack_snapshot", value={"slug": pack}
    )
    monkeypatch.setattr(config, "get_packs_roots", lambda: [tmp_path])

    err = _raised(lambda: config.load_industry_pack(pack))
    version = _raised(lambda: scheduler.workspace_pack_version(db_conn, workspace_id=ws))

    assert isinstance(err, config.PackValidationError), err
    assert version is None, version


def test_a_revised_brief_keeps_its_format_and_funnel_stage(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    seen: dict[str, Any] = {}
    stored = {"payload": {"format": "newsletter", "funnel_stage": "bofu", "research_depth": "deep"}}
    ws, owner = make_workspace(db_conn, "i301-revise")
    monkeypatch.setattr(db, "get_latest_brief_for_opportunity", lambda *a, **k: stored)
    monkeypatch.setattr(
        services, "_execute_generate_brief", lambda conn, params: seen.update(params) or {}
    )

    services.revise_brief(
        db_conn,
        workspace_id=ws,
        opportunity_id=uuid.uuid4(),
        user_id=owner,
        findings=["x"],
    )

    kept = (seen.get("format_slug"), seen.get("funnel_stage"), seen.get("research_depth"))
    assert kept == ("newsletter", "bofu", "deep")


def test_a_stored_format_with_other_case_is_made_again() -> None:
    existing = {"payload": {"format": "Blog"}}

    assert services._brief_needs_regeneration(existing, {}, {"format_slug": "blog"}) is True


def test_the_write_preview_refuses_a_brief_with_an_unknown_format(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    row = {"id": uuid.uuid4(), "version": 1, "payload": {"format": "nope"}}
    ws, owner = make_workspace(db_conn, "i301-preview")
    monkeypatch.setattr(services, "_latest_approved_brief", lambda *a, **k: row)
    monkeypatch.setattr(services, "_check_draft_revision_left", lambda *a, **k: None)
    monkeypatch.setattr(services, "_ai_action_estimate", lambda *a, **k: {})
    monkeypatch.setattr(services, "_tokens_out_or", lambda *a, **k: 1)
    monkeypatch.setattr(services, "_monthly_budget_view", lambda *a, **k: {})

    err = _raised(
        lambda: services.preview_write_draft(
            db_conn,
            workspace_id=ws,
            brief_id=uuid.uuid4(),
            user_id=owner,
        )
    )

    assert isinstance(err, ValueError), err
    assert "force" in str(err)


def test_the_pack_version_ignores_stray_files_and_line_endings(tmp_path: Path) -> None:
    versions = []
    for name, body, stray in (("lf", b"a: 1\nb: 2\n", False), ("crlf", b"a: 1\r\nb: 2\r\n", True)):
        pack = tmp_path / name / "formats" / "blog"
        pack.mkdir(parents=True)
        (pack / "format.yaml").write_bytes(body)
        if stray:
            (pack / ".DS_Store").write_bytes(b"junk")
            (pack / "format.yaml~").write_bytes(b"junk")
        versions.append(
            config.compute_pack_version(
                "none", None, packs_dir=tmp_path / name, prompts_dir=tmp_path / "none"
            )
        )

    assert versions[0] == versions[1]


def test_a_stored_brief_with_an_unknown_format_is_not_returned(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    existing = {"id": uuid.uuid4(), "payload": {"format": "nope"}}
    ws, owner = make_workspace(db_conn, "i301-stored")
    monkeypatch.setattr(db, "get_opportunity_context", lambda *a, **k: {"run_id": uuid.uuid4()})
    monkeypatch.setattr(db, "get_latest_brief_for_opportunity", lambda *a, **k: existing)

    err = _raised(
        lambda: services.get_or_create_mcp_brief(
            db_conn,
            workspace_id=ws,
            opportunity_id=uuid.uuid4(),
            user_id=owner,
            format_slug="nope",
        )
    )

    assert isinstance(err, ValueError), err
    assert "Unknown format_slug" in str(err)


def test_a_bad_value_in_a_pack_file_does_not_block_a_run(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    pack = f"date-{uuid.uuid4().hex[:8]}"
    folder = tmp_path / "industries" / pack
    folder.mkdir(parents=True)
    (folder / "profile.yaml").write_text("description: 2026-13-45\n", encoding="utf-8")
    ws, _ = make_workspace(db_conn, "i303-date")
    db_conn.execute("UPDATE workspaces SET industry_pack = %s WHERE id = %s", (pack, ws))
    db.set_workspace_config_key(
        db_conn, workspace_id=ws, key="industry_pack_snapshot", value={"slug": pack}
    )
    monkeypatch.setattr(config, "get_packs_roots", lambda: [tmp_path])

    loaded = _raised(lambda: config.load_industry_pack(pack))
    version = _raised(lambda: scheduler.workspace_pack_version(db_conn, workspace_id=ws))

    assert isinstance(loaded, config.PackValidationError), loaded
    assert version is None, version


def test_a_version_that_cannot_be_computed_is_marked_unavailable(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    ws, _ = make_workspace(db_conn, "i303-unavailable")

    def _fail(*_a: Any, **_k: Any) -> str:
        raise OSError("unreadable")

    monkeypatch.setattr(config, "compute_pack_version", _fail)

    assert scheduler.workspace_pack_version(db_conn, workspace_id=ws) == "unavailable"


def test_an_import_into_a_brief_with_an_unknown_format_stores_nothing(
    db_conn: psycopg.Connection[Any],
) -> None:
    ctx = _seed_draft_bundle(db_conn)
    ws, brief_id = ctx["workspace_id"], ctx["brief_row"]["id"]
    db_conn.execute(
        "UPDATE briefs SET payload = jsonb_set(payload, '{format}', '\"nope\"') WHERE id = %s",
        (brief_id,),
    )

    def _rows() -> tuple[Any, ...]:
        return tuple(
            db_conn.execute(query, (ws,)).fetchone()
            for query in (
                "SELECT count(*) FROM drafts WHERE workspace_id = %s",
                "SELECT count(*) FROM draft_claims WHERE workspace_id = %s",
                "SELECT count(*) FROM events WHERE workspace_id = %s",
            )
        )

    before = _rows()
    err = _raised(
        lambda: services.import_external_draft(
            db_conn,
            workspace_id=ws,
            user_id=ctx["user_id"],
            brief_id=brief_id,
            markdown_text=MD,
            offline=True,
        )
    )

    assert isinstance(err, ValueError), err
    assert "force" in str(err)
    assert _rows() == before
