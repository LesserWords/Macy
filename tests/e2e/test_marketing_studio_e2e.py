"""Offline Playwright E2E journey J-STUDIO: Team editor and Solo Pocket in Studio (M15-04)."""

from __future__ import annotations

import contextlib
import os
import re
import socket
import subprocess
import sys
import uuid
from collections.abc import Generator
from pathlib import Path
from typing import Any

import psycopg
import pytest
from playwright.sync_api import Page, expect, sync_playwright

from engine import db, passwords, services
from tests.e2e.editorial_helpers import _wait_for_http, create_isolated_modes_db
from tests.test_m15_03_draft_studio_api import PASSWORD, _bed

ROOT_DIR = Path(__file__).resolve().parent.parent.parent
WEB_DIST = ROOT_DIR / "web" / "dist"
TEAM_CAPS = ["core-compliance", "seo-audit", "editorial-pipeline", "team-collab", "remote-mcp"]


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def _seed(db_url: str) -> dict[str, Any]:
    with psycopg.connect(db_url) as conn:
        bed = _bed(conn, "jstudio")
        services.set_enabled_capabilities(
            conn,
            workspace_id=bed["workspace_id"],
            user_id=bed["creator_id"],
            enabled_capabilities=TEAM_CAPS,
        )
        solo_slug = f"solo-{uuid.uuid4().hex[:6]}"
        solo_email = f"solo-{uuid.uuid4().hex[:6]}@example.com"
        services.create_workspace(conn, slug=solo_slug, name="Solo Pocket")
        solo = services.add_workspace_owner(conn, workspace_slug=solo_slug, email=solo_email)
        services.set_enabled_capabilities(
            conn,
            workspace_id=solo["workspace"]["workspace_id"],
            user_id=solo["user"]["user_id"],
            enabled_capabilities=["core-compliance"],
        )
        db.set_user_password_hash(
            conn, user_id=solo["user"]["user_id"], password_hash=passwords.hash_password(PASSWORD)
        )
        conn.commit()
    return {"editor": bed["editor"]["email"], "solo": solo_email}


@pytest.fixture
def studio(tmp_path: Path) -> Generator[tuple[str, dict[str, Any]], None, None]:
    """Run the Studio API with the built SPA on an isolated database."""
    assert (WEB_DIST / "index.html").is_file(), "Build the SPA first: npm --prefix web run build"
    with create_isolated_modes_db() as db_url:
        users = _seed(db_url)
        port = _free_port()
        base = f"http://127.0.0.1:{port}"
        env = os.environ.copy()
        env.update(
            {
                "APP_ENV": "test",
                "DATABASE_URL": db_url,
                "MCP_PUBLIC_URL": base,
                "MACY_DATA_DIR": str(tmp_path),
            }
        )
        proc = subprocess.Popen(  # noqa: S603
            [sys.executable, "-m", "uvicorn", "engine.api.app:create_api_app", "--factory"]
            + ["--host", "127.0.0.1", "--port", str(port)],
            cwd=str(ROOT_DIR),
            env=env,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.STDOUT,
        )
        try:
            _wait_for_http(f"{base}/healthz")
            yield base, users
        finally:
            proc.terminate()
            with contextlib.suppress(Exception):
                proc.wait(timeout=10)


def _sign_in(page: Page, base: str, email: str) -> None:
    page.goto(f"{base}/")
    page.get_by_placeholder(re.compile("Email|E-mail")).fill(email)
    page.get_by_placeholder(re.compile("Password|Senha")).fill(PASSWORD)
    page.get_by_role("button", name=re.compile("^(Sign in|Entrar)$")).click()
    expect(page.get_by_role("navigation")).to_be_visible()


def _nav(page: Page, label: str) -> None:
    page.get_by_role("navigation").get_by_role("button", name=re.compile(label)).click()


def test_j_studio_team_editor_and_solo_pocket(studio: tuple[str, dict[str, Any]]) -> None:
    base, users = studio
    page_errors: list[str] = []
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page(locale="en-US")
        page.on("pageerror", lambda err: page_errors.append(str(err)))

        # Team editor: edit a draft and send it back to the quality check.
        _sign_in(page, base, users["editor"])
        _nav(page, "Draft Studio|Estúdio")
        page.get_by_role("button", name=re.compile("Varejo Optico")).click()
        title = page.get_by_label(re.compile("^(Title|Título)"))
        title.fill("Varejo: guia de lentes digitais")
        page.get_by_role("button", name=re.compile("Save changes|Salvar")).click()
        expect(page.get_by_role("button", name=re.compile("Check again|Verificar"))).to_be_visible()
        page.get_by_role("tab", name=re.compile("Fact Check|Checagem")).click()
        expect(page.get_by_text(re.compile("Verified source|Fonte verificada"))).to_be_visible()

        # Site & SEO Health: a private address gets a plain-language error, no stack trace.
        _nav(page, "SEO")
        page.get_by_label(re.compile("Page address|Endereço")).fill("http://127.0.0.1/")
        page.get_by_role("button", name=re.compile("Check page|Verificar página")).click()
        alert = page.get_by_role("alert")
        expect(alert).to_be_visible()
        expect(alert).not_to_contain_text("Traceback")

        # Connect AI: remote connector URL and a personal token for IDEs.
        _nav(page, "Connect AI|Conectar IA")
        drawer = page.get_by_role("dialog")
        expect(drawer.get_by_text(f"{base}/mcp", exact=True)).to_be_visible()
        drawer.get_by_role("button", name=re.compile("Create personal token|Criar token")).click()
        expect(drawer.locator("code").filter(has_text=re.compile(r"^macy_pat_"))).to_be_visible()
        # Token list: the new token is listed and Revoke removes it (M16-01).
        tokens = drawer.get_by_role("list", name=re.compile("personal tokens|tokens pessoais"))
        expect(tokens).to_contain_text("Cursor / Antigravity")
        drawer.get_by_role("button", name=re.compile("(Revoke|Revogar) Cursor")).click()
        expect(tokens).not_to_contain_text("Cursor / Antigravity")
        drawer.get_by_role("button", name=re.compile("Close|Fechar")).click()

        # Language toggle switches the whole Studio.
        nav = page.get_by_role("navigation")
        before = nav.inner_text()
        page.get_by_role("button", name=re.compile(r"English \(US\)|Português \(BR\)")).click()
        expect(nav).not_to_have_text(before)

        # Solo Pocket: uncluttered navigation and the local stdio command.
        context = browser.new_context(locale="en-US")
        solo = context.new_page()
        solo.on("pageerror", lambda err: page_errors.append(str(err)))
        _sign_in(solo, base, users["solo"])
        solo_nav = solo.get_by_role("navigation")
        expect(solo_nav).not_to_contain_text(re.compile("Content Ideas|SEO"))
        _nav(solo, "Connect AI|Conectar IA")
        expect(solo.get_by_text("macy mcp --transport stdio")).to_be_visible()
        browser.close()

    assert page_errors == []


def test_ci_builds_studio_spa_before_python_tests() -> None:
    """CI `test` job builds web/dist so J-STUDIO runs against the real SPA (M15-04)."""
    ci = (ROOT_DIR / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    test_job = ci.split("\n  test:\n", 1)[1].split("\n  web:\n", 1)[0]
    build = test_job.index("npm --prefix web run build")
    assert test_job.index("npm --prefix web ci") < build < test_job.index("run: uv run pytest")
