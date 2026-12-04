"""Offline Playwright E2E journey J-TEAM (Admin invites Editor -> Editor redeems & approves)."""

from __future__ import annotations

import contextlib
import os
import re
import subprocess
import sys
import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

import psycopg
import pytest
from playwright.sync_api import sync_playwright

from engine import db, services
from tests.e2e.editorial_helpers import (
    ROOT_DIR,
    _free_port,
    _wait_for_http,
    create_isolated_modes_db,
)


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


def _run_playwright_invite_flow(
    base_url: str,
    *,
    admin_pw: str,
    editor_pw: str,
) -> None:
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)

        # 1. Admin signs in and creates Magic Invite Link in Team & Invites UI
        ctx_admin = browser.new_context()
        page_admin = ctx_admin.new_page()
        page_admin.goto(base_url, wait_until="networkidle")
        page_admin.get_by_label(re.compile(r"^Email$|^E-mail$")).fill("admin@example.com")
        page_admin.get_by_label(re.compile(r"^Password$|^Senha$")).fill(admin_pw)
        page_admin.get_by_role("button", name=re.compile(r"Sign in|Entrar")).click()

        sidebar = page_admin.locator('[data-testid="stSidebar"]')
        sidebar.get_by_text(re.compile(r"Team & Invites|Equipe e Convites")).click()
        page_admin.get_by_label(re.compile(r"Teammate Email|E-mail do Membro")).fill(
            "editor@example.com"
        )
        page_admin.get_by_role(
            "button", name=re.compile(r"Generate Invite Link|Gerar Link de Convite")
        ).click()

        code_locator = page_admin.locator("code", has_text="?invite=macy_inv_")
        code_locator.wait_for(timeout=15000)
        invite_rel = code_locator.inner_text().strip()
        ctx_admin.close()

        # 2. Editor opens Magic Invite URL in a clean browser session and joins
        ctx_editor = browser.new_context()
        page_editor = ctx_editor.new_page()
        page_editor.goto(f"{base_url}/{invite_rel}", wait_until="networkidle")
        page_editor.get_by_text(
            re.compile(r"Join Workspace|Entrar no Espaço de Trabalho")
        ).wait_for(timeout=15000)
        page_editor.get_by_label(re.compile(r"Your Name|Seu Nome")).fill("Marketing Editor")
        pw_box = page_editor.get_by_label(re.compile(r"Choose Password|Escolha uma Senha"))
        pw_box.fill(editor_pw)
        pw_box.press("Tab")
        page_editor.get_by_role(
            "button", name=re.compile(r"Accept Invitation|Aceitar Convite")
        ).click()

        page_editor.get_by_text(re.compile(r"Welcome back|Bem-vindo")).first.wait_for(timeout=20000)
        ctx_editor.close()
        browser.close()


def test_j_team_invite_redemption_and_editor_workflow(tmp_path: Path) -> None:
    """J-TEAM: Admin creates invite in UI -> Editor redeems -> approves Gate 1."""
    admin_pw = f"adm-pw-{uuid.uuid4().hex[:8]}"
    editor_pw = f"edt-pw-{uuid.uuid4().hex[:8]}"

    with create_isolated_modes_db() as db_url:
        seeded = _seed_j_team_workspace(db_url, admin_pw=admin_pw)
        port = _free_port()
        base_url = f"http://127.0.0.1:{port}"
        env = os.environ.copy()
        env.update(
            {
                "APP_ENV": "development",
                "ENVIRONMENT": "development",
                "POCKET_MODE": "true",
                "AUTO_MIGRATE": "false",
                "EMBEDDED_WORKER": "false",
                "AUTH_MODE": "local",
                "DATABASE_URL": db_url,
                "MIGRATION_DATABASE_URL": db_url,
                "MACY_DATA_DIR": str(tmp_path / "team_data"),
            }
        )
        for key in ("GOOGLE_CLIENT_ID", "GOOGLE_CLIENT_SECRET", "MACY_TEST_USER_EMAIL"):
            env.pop(key, None)

        proc = subprocess.Popen(  # noqa: S603
            [
                sys.executable,
                "-m",
                "streamlit",
                "run",
                "app.py",
                "--server.port",
                str(port),
                "--server.address",
                "127.0.0.1",
                "--server.headless",
                "true",
                "--browser.gatherUsageStats",
                "false",
            ],
            cwd=str(ROOT_DIR),
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
        )
        try:
            _wait_for_http(base_url)
            _run_playwright_invite_flow(base_url, admin_pw=admin_pw, editor_pw=editor_pw)

            with psycopg.connect(db_url) as conn:
                ed_user = services.get_user_by_email(conn, email="editor@example.com")
                assert ed_user is not None
                ed_id = ed_user["user_id"]
                approved = services.decide_topic(
                    conn,
                    workspace_id=seeded["workspace_id"],
                    opportunity_id=seeded["opp_id"],
                    decision="approved",
                    user_id=ed_id,
                )
                assert approved["decided_by"] == ed_id
                with pytest.raises(PermissionError):
                    services.save_integration(
                        conn,
                        workspace_id=seeded["workspace_id"],
                        user_id=ed_id,
                        port="llm",
                        plugin="fake",
                        settings={},
                    )
        finally:
            proc.terminate()
            with contextlib.suppress(Exception):
                proc.wait(timeout=10)
