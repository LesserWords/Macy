"""Offline Playwright E2E journey J-TEAM in Studio: invite, join, and editor approval."""

from __future__ import annotations

import re
import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

import psycopg
import pytest
from playwright.sync_api import Browser, expect, sync_playwright

from engine import db, services
from tests.e2e.editorial_helpers import create_isolated_modes_db, studio_server


def _seed_j_team_workspace(db_url: str, *, admin_pw: str) -> dict[str, Any]:
    with psycopg.connect(db_url) as conn:
        ws = services.create_workspace(conn, slug="team-e2e", name="Team Marketing E2E")
        ws_id = ws["workspace_id"]
        owner = services.add_workspace_owner(
            conn, workspace_slug="team-e2e", email="admin@example.com"
        )
        admin_id = owner["user"]["user_id"]
        services.set_local_password(conn, user_id=admin_id, password=admin_pw)
        services.set_enabled_capabilities(
            conn,
            workspace_id=ws_id,
            user_id=admin_id,
            enabled_capabilities=["core-compliance", "editorial-pipeline", "team-collab"],
        )
        services.set_user_ui_locale(conn, user_id=admin_id, ui_locale="en-US")
        services.apply_integration_preset(
            conn, workspace_id=ws_id, user_id=admin_id, preset_name="pocket_free"
        )
        services.save_integration(
            conn,
            workspace_id=ws_id,
            user_id=admin_id,
            port="publisher",
            plugin="fake",
            settings={},
        )
        camp = services.save_campaign(
            conn,
            workspace_id=ws_id,
            user_id=admin_id,
            name="Weekly Marketing",
            locale="en-US",
            market="US",
            articles_per_week=2,
            schedule_cron="0 9 * * 1",
            monthly_cap_usd=Decimal("100.00"),
            run_cap_usd=Decimal("20.00"),
        )
        now = datetime.now(UTC)
        run_id = db.create_run(
            conn,
            workspace_id=ws_id,
            campaign_id=camp["id"],
            trigger="manual",
            status="completed",
            window_start=now - timedelta(days=7),
            window_end=now,
            run_cap_usd=Decimal("20.00"),
            code_version="v0.4.0",
            pack_version="general-v1",
            created_by=admin_id,
        )
        src = db.create_source(
            conn,
            workspace_id=ws_id,
            industry_pack="general",
            name="Industry News",
            domain="news.example.com",
            url="https://news.example.com",
            fetch_mode="feed",
            feed_url="https://news.example.com/rss",
            tier=1,
            role="news",
            locales=["en-US"],
            topics=["marketing"],
            enabled=True,
        )
        doc = db.upsert_document(
            conn,
            workspace_id=ws_id,
            source_id=src["id"],
            url="https://news.example.com/1",
            canonical_url="https://news.example.com/1",
            title="Marketing Trends",
            date_status="verified",
            fetch_status="ok",
            meta={"source_role": "news"},
        )
        rr = db.upsert_research_record(
            conn,
            workspace_id=ws_id,
            run_id=run_id,
            document_id=doc["id"],
            status="verified",
            schema_version=1,
            payload={"headline": "Marketing Trends"},
        )
        opp = db.upsert_opportunity(
            conn,
            workspace_id=ws_id,
            run_id=run_id,
            record_id=rr["id"],
            scores={"relevance": 85},
            total=Decimal("85.00"),
            rank=1,
            funnel_stage="mofu",
            confidence="high",
            angle="Actionable checklist",
            status="scored",
        )
        conn.commit()
        return {"workspace_id": ws_id, "admin_id": admin_id, "opp_id": opp["id"]}


def _invite_join_and_approve(
    browser: Browser, base_url: str, *, admin_pw: str, editor_pw: str
) -> None:
    # 1. Admin signs in and creates an invite in Workspace Settings → Team.
    admin = browser.new_context(locale="en-US").new_page()
    admin.goto(f"{base_url}/")
    admin.get_by_placeholder("Email").fill("admin@example.com")
    admin.get_by_placeholder("Password").fill(admin_pw)
    admin.get_by_role("button", name="Sign in").click()
    admin.get_by_role("navigation").get_by_role("button", name="Settings").click()
    # M17-01: Settings is a deck of tiles; a form shows only after its tile opens, one at a time.
    invite_email = admin.get_by_label("Email to invite")
    expect(invite_email).to_have_count(0)
    admin.get_by_role("button", name=re.compile("^Features and team")).click()
    invite_email.fill("editor@example.com")
    admin.get_by_label("Role for the invite").select_option("editor")
    admin.get_by_role("button", name="Send invite").click()
    link = admin.locator("code").filter(has_text="?invite=")
    expect(link).to_be_visible()
    invite_url = link.inner_text().strip()
    assert invite_url.startswith(f"{base_url}/?invite=")
    admin.get_by_role("button", name=re.compile("^Campaign")).click()
    expect(invite_email).to_have_count(0)

    # 2. Editor opens the link in a clean session, chooses a password, and joins (pt-BR UI).
    editor = browser.new_context(locale="pt-BR").new_page()
    editor.goto(invite_url)
    expect(editor.get_by_role("heading", name=re.compile("Team Marketing E2E"))).to_be_visible()
    password = editor.get_by_label(re.compile("^(Password|Senha)$"))
    join = editor.get_by_role("button", name=re.compile("Join workspace|Entrar no espaço"))
    password.fill("elevenchars")
    join.click()
    expect(editor.get_by_role("alert")).to_contain_text("Ela deve ter de 12 a 256 caracteres")
    expect(password).to_be_focused()
    password.fill(editor_pw)
    join.click()

    # 3. Editor approves the waiting idea in Content Ideas.
    nav = editor.get_by_role("navigation")
    # #271: joining hashes the password (PBKDF2), which takes seconds on a loaded machine.
    expect(nav).to_be_visible(timeout=30_000)
    nav.get_by_role("button", name=re.compile("^(Ideas|Ideias)")).click()
    expect(editor.get_by_text("Actionable checklist").first).to_be_visible()
    # The card hides at once; wait for the decision itself before the browser closes.
    with editor.expect_response(re.compile(r"/api/v1/ideas/[^/]+/decide$")) as decided:
        editor.get_by_role("button", name=re.compile("^(Approve|Aprovar)$")).first.click()
    assert decided.value.ok
    expect(editor.get_by_text(re.compile("No new ideas|Nenhuma"))).to_be_visible()


def test_j_team_invite_redemption_and_editor_workflow(tmp_path: Path) -> None:
    """J-TEAM: admin invites in Studio → editor joins on the join page → editor approves Gate 1."""
    admin_pw = f"adm-pw-{uuid.uuid4().hex[:8]}"
    editor_pw = f"edt-pw-{uuid.uuid4().hex[:8]}"

    with create_isolated_modes_db() as db_url:
        seeded = _seed_j_team_workspace(db_url, admin_pw=admin_pw)
        env = {"DATABASE_URL": db_url, "MACY_DATA_DIR": str(tmp_path / "team_data")}
        with studio_server(env) as base_url, sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            _invite_join_and_approve(browser, base_url, admin_pw=admin_pw, editor_pw=editor_pw)
            browser.close()

        with psycopg.connect(db_url) as conn:
            ed_user = services.get_user_by_email(conn, email="editor@example.com")
            assert ed_user is not None
            ed_id = ed_user["user_id"]
            opp = db.get_opportunity(
                conn, workspace_id=seeded["workspace_id"], opportunity_id=seeded["opp_id"]
            )
            assert opp is not None
            assert opp["status"] == "approved"
            assert opp["decided_by"] == ed_id
            with pytest.raises(PermissionError):
                services.save_integration(
                    conn,
                    workspace_id=seeded["workspace_id"],
                    user_id=ed_id,
                    port="llm",
                    plugin="fake",
                    settings={},
                )
