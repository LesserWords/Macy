"""Offline Playwright E2E journey J-STUDIO: Team editor and Solo Pocket in Studio (M15-04)."""

from __future__ import annotations

import contextlib
import hashlib
import json
import os
import re
import socket
import subprocess
import sys
import uuid
from collections.abc import Callable, Generator, Iterator
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

import psycopg
import pytest
from playwright.sync_api import (
    Browser,
    Dialog,
    Locator,
    Page,
    Playwright,
    Route,
    expect,
    sync_playwright,
)
from psycopg.types.json import Jsonb

from engine import db, passwords, services
from tests.e2e.editorial_helpers import _wait_for_http, create_isolated_modes_db
from tests.test_m15_03_draft_studio_api import PASSWORD, _bed
from tests.test_m18_06_gate2 import make_evaluable
from tests.test_studio_draft_list_api import _add_idea as list_idea
from tests.test_studio_draft_list_api import _bed as list_bed
from tests.test_studio_draft_list_api import _publish as list_publish

ROOT_DIR = Path(__file__).resolve().parent.parent.parent
WEB_DIST = ROOT_DIR / "web" / "dist"
TEAM_CAPS = ["core-compliance", "seo-audit", "editorial-pipeline", "team-collab", "remote-mcp"]


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


CRITERIA = ("novelty", "audience_fit", "brand_fit", "competitor_gap", "trend", "urgency")


def _seed_ideas(conn: psycopg.Connection[Any], ws_id: uuid.UUID, user_id: uuid.UUID) -> None:
    """Three scored ideas with the six-criteria breakdown that Content Ideas shows (M17-01)."""
    now = datetime.now(UTC)
    camp = services.save_campaign(
        conn,
        workspace_id=ws_id,
        user_id=user_id,
        name="Desk Campaign",
        locale="en-US",
        market="US",
        articles_per_week=1,
        schedule_cron="0 9 * * 1",
        monthly_cap_usd=Decimal("50.00"),
        run_cap_usd=Decimal("10.00"),
    )
    run_id = db.create_run(
        conn,
        workspace_id=ws_id,
        campaign_id=camp["id"],
        trigger="manual",
        status="completed",
        window_start=now - timedelta(days=7),
        window_end=now,
        run_cap_usd=Decimal("10.00"),
        code_version="v0.6.0",
        pack_version="general-v1",
        created_by=user_id,
    )
    src = db.create_source(
        conn,
        workspace_id=ws_id,
        industry_pack="general",
        name="Desk Source",
        domain="desk.example.com",
        url="https://desk.example.com",
        fetch_mode="feed",
        feed_url="https://desk.example.com/rss",
        tier=1,
        role="news",
        locales=["en-US"],
        topics=["marketing"],
        enabled=True,
    )
    for idx, total in enumerate((88, 70, 52), start=1):
        url = f"https://desk.example.com/item-{idx}"
        doc = db.upsert_document(
            conn,
            workspace_id=ws_id,
            source_id=src["id"],
            url=url,
            canonical_url=url,
            title=f"Desk Item {idx}",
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
            payload={"headline": f"Desk Idea {idx}", "summary": f"Why idea {idx} matters."},
        )
        scores = {
            name: {"score": total // 10, "evidence": f"{name} evidence {idx}", "is_estimate": False}
            for name in CRITERIA
        }
        db.upsert_opportunity(
            conn,
            workspace_id=ws_id,
            run_id=run_id,
            record_id=rr["id"],
            scores=scores,
            total=Decimal(total),
            rank=idx,
            funnel_stage="tofu",
            confidence="high",
            angle=f"Angle {idx}",
            status="scored",
        )


def _seed(db_url: str) -> dict[str, Any]:
    with psycopg.connect(db_url) as conn:
        bed = _bed(conn, "jstudio")
        make_evaluable(conn, bed["draft"]["id"], long_body=False)
        services.set_enabled_capabilities(
            conn,
            workspace_id=bed["workspace_id"],
            user_id=bed["creator_id"],
            enabled_capabilities=TEAM_CAPS,
        )
        _seed_ideas(conn, bed["workspace_id"], bed["creator_id"])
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
        fresh_slug = f"fresh-{uuid.uuid4().hex[:6]}"
        fresh_email = f"fresh-{uuid.uuid4().hex[:6]}@example.com"
        services.create_workspace(conn, slug=fresh_slug, name="Fresh Desk")
        fresh = services.add_workspace_owner(conn, workspace_slug=fresh_slug, email=fresh_email)
        services.set_enabled_capabilities(
            conn,
            workspace_id=fresh["workspace"]["workspace_id"],
            user_id=fresh["user"]["user_id"],
            enabled_capabilities=["core-compliance", "editorial-pipeline"],
        )
        db.set_user_password_hash(
            conn, user_id=fresh["user"]["user_id"], password_hash=passwords.hash_password(PASSWORD)
        )
        conn.commit()
    return {
        "editor": bed["editor"]["email"],
        "viewer": bed["viewer"]["email"],
        "draft_id": str(bed["draft"]["id"]),
        "solo": solo_email,
        "fresh": fresh_email,
        "db_url": db_url,
        "workspace_id": str(bed["workspace_id"]),
    }


@pytest.fixture(scope="module")
def studio_origin(
    tmp_path_factory: pytest.TempPathFactory,
) -> Generator[tuple[str, str], None, None]:
    """One Studio API (built SPA) and one isolated database for every journey in this file."""
    assert (WEB_DIST / "index.html").is_file(), "Build the SPA first: npm --prefix web run build"
    with create_isolated_modes_db() as db_url:
        port = _free_port()
        base = f"http://127.0.0.1:{port}"
        env = os.environ.copy()
        env.update(
            {
                "APP_ENV": "test",
                "DATABASE_URL": db_url,
                "MCP_PUBLIC_URL": base,
                "MACY_DATA_DIR": str(tmp_path_factory.mktemp("studio")),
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
            yield base, db_url
        finally:
            proc.terminate()
            with contextlib.suppress(Exception):
                proc.wait(timeout=10)


@pytest.fixture
def studio(studio_origin: tuple[str, str]) -> tuple[str, dict[str, Any]]:
    """Fresh workspaces and users per journey: seeds use unique slugs, so data never overlaps."""
    base, db_url = studio_origin
    return base, _seed(db_url)


def _sign_in(page: Page, base: str, email: str) -> None:
    page.goto(f"{base}/")
    page.get_by_placeholder(re.compile("Email|E-mail")).fill(email)
    page.get_by_placeholder(re.compile("Password|Senha")).fill(PASSWORD)
    # #271: sign-in hashes the password (PBKDF2), which takes seconds on a loaded machine.
    # Wait for its response, not for a fixed 5 s.
    with page.expect_response(re.compile(r"/api/v1/auth/login$"), timeout=30_000) as login:
        page.get_by_role("button", name=re.compile("^(Sign in|Entrar)$")).click()
    assert login.value.ok
    expect(page.get_by_role("navigation", name="Main navigation")).to_be_visible()


def _nav(page: Page, label: str) -> None:
    page.get_by_role("navigation", name="Main navigation").get_by_role(
        "button", name=re.compile(label)
    ).click()


def _quick_check(page: Page) -> None:
    """M18-06 S6: the free Quick check runs only the deterministic checks and leaves `draft`."""
    full = page.get_by_role("button", name=re.compile("^(Full check|Verificação completa)$"))
    expect(full).to_be_visible()
    page.get_by_role("button", name=re.compile("Quick check|Verificação rápida")).click()
    expect(full).to_be_hidden()


def test_j_studio_quick_check_approve_asks_first(studio: tuple[str, dict[str, Any]]) -> None:
    """#229: approving a draft that only had the free Quick check asks for confirmation first."""
    base, users = studio
    # The state a passing Quick check leaves: Gate 2 with a deterministic report and no score.
    with psycopg.connect(users["db_url"]) as conn:
        conn.execute(
            "UPDATE quality_reports SET score = NULL, evaluator_model = 'deterministic',"
            " prompt_version = 'deterministic:v1' WHERE draft_id = %s",
            (users["draft_id"],),
        )
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page(locale="en-US")
        _sign_in(page, base, users["editor"])
        page.get_by_role("combobox", name=re.compile("^(Language|Idioma)$")).select_option("en-US")
        _nav(page, "^Drafts$")
        page.get_by_role("button", name=re.compile("Varejo Optico")).click()
        expect(page.get_by_text("Quick check only — no AI review")).to_be_visible()
        approve = page.get_by_role("button", name="Approve", exact=True)
        approve.click()
        dialog = page.get_by_role("dialog", name="Approve without AI review?")
        dialog.get_by_role("button", name="Cancel").click()
        expect(dialog).to_be_hidden()
        expect(approve).to_be_visible()
        approve.click()
        dialog.get_by_role("button", name="Approve anyway").click()
        expect(approve).to_be_hidden()
        browser.close()


def _record_spend(users: dict[str, Any]) -> None:
    """Spend for the #276 step: Home must show the usage ledger total (the seed holds 0.08)."""
    with psycopg.connect(users["db_url"]) as conn:
        db.record_usage(
            conn,
            workspace_id=uuid.UUID(users["workspace_id"]),
            stage="research",
            kind="llm",
            vendor="fake",
            cost_usd=Decimal("8.40"),
        )


def test_j_studio_team_editor_and_solo_pocket(studio: tuple[str, dict[str, Any]]) -> None:
    base, users = studio
    page_errors: list[str] = []
    _record_spend(users)
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page(locale="en-US")
        page.on("pageerror", lambda err: page_errors.append(str(err)))

        # Team editor: edit a draft and send it back to the quality check.
        _sign_in(page, base, users["editor"])
        # #276: Home shows the month's spend from the usage ledger.
        expect(page.get_by_text(re.compile(r"\$8\.48 \S+ \$50\.00"))).to_be_visible()
        _nav(page, "^(Drafts|Rascunhos)$")
        page.get_by_role("button", name=re.compile("Varejo Optico")).click()
        # M17-01: drafts open for reading; fields appear only after "Edit text".
        expect(page.get_by_role("article").get_by_role("heading", level=1)).to_be_visible()
        page.get_by_role("button", name=re.compile("Edit text|Editar texto")).click()
        title = page.get_by_label(re.compile("^(Title|Título)"))
        title.fill("Varejo: guia de lentes digitais")
        page.get_by_role("button", name=re.compile("Save changes|Salvar")).click()
        _quick_check(page)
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

        # The language menu switches the whole Studio (M18-04 Y9).
        nav = page.get_by_role("navigation")
        before = nav.inner_text()
        language = page.get_by_role("combobox", name=re.compile("^(Language|Idioma)$"))
        language.select_option("pt-BR" if language.input_value() == "en-US" else "en-US")
        expect(nav).not_to_have_text(before)

        # Solo Pocket: uncluttered navigation and the local stdio command.
        context = browser.new_context(locale="en-US")
        solo = context.new_page()
        solo.on("pageerror", lambda err: page_errors.append(str(err)))
        _sign_in(solo, base, users["solo"])
        solo_nav = solo.get_by_role("navigation")
        expect(solo_nav).not_to_contain_text(re.compile("Ideas|SEO"))
        _nav(solo, "Connect AI|Conectar IA")
        expect(solo.get_by_text("macy mcp --transport stdio")).to_be_visible()
        browser.close()

    assert page_errors == []


def _serious_axe_violations(page: Page, view: str) -> list[str]:
    from axe_playwright_python.sync_playwright import Axe

    results = Axe().run(page)
    violations = dict(getattr(results, "response", results)).get("violations", [])
    return [
        f"{view}: {v['id']} ({v['impact']})"
        for v in violations
        if v.get("impact") in {"serious", "critical"}
    ]


def test_j_studio_views_have_no_serious_axe_violations(studio: tuple[str, dict[str, Any]]) -> None:
    """M17-01 accessibility gate: Desk, Ideas, Draft Studio, SEO, and Connect AI pass axe (#98)."""
    base, users = studio
    found: list[str] = []
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        # Reduced motion so axe never scans a view mid-transition.
        page = browser.new_page(locale="en-US", reduced_motion="reduce")
        _sign_in(page, base, users["editor"])
        found += _serious_axe_violations(page, "Desk")
        _nav(page, "^(Ideas|Ideias)")
        found += _serious_axe_violations(page, "Content Ideas")
        _nav(page, "^(Drafts|Rascunhos)$")
        page.get_by_role("button", name=re.compile("Varejo Optico")).click()
        expect(page.get_by_role("article")).to_be_visible()
        found += _serious_axe_violations(page, "Draft Studio")
        _nav(page, "SEO")
        found += _serious_axe_violations(page, "Site & SEO Health")
        _nav(page, "Connect AI|Conectar IA")
        expect(page.get_by_role("dialog")).to_be_visible()
        found += _serious_axe_violations(page, "Connect AI")
        browser.close()
    assert found == []


PASSAGE = "Organize o catalogo e treine a equipe de balcao."
SECOND_PASSAGE = "O mercado de varejo optico cresceu 8% no 3T26."


def _seed_many_findings(db_url: str, ws_id: uuid.UUID) -> None:
    """Enough checklist findings that the notes panel is taller than a 900 px screen.

    The first two quote two sentences of the draft (M18-06 S2, #217).
    """
    quoted = [
        {
            "criterion": "generic_section",
            "severity": "major",
            "detail": "Say which catalogue and which training.",
            "responsible_module": "write",
            "quote": PASSAGE,
        },
        {
            "criterion": "voice_drift",
            "severity": "minor",
            "detail": "Off brand voice.",
            "responsible_module": "write",
            "quote": SECOND_PASSAGE,
        },
    ]
    findings = quoted + [
        {
            "criterion": f"clarity_and_structure_{n}",
            "severity": "minor",
            "detail": f"Finding {n}: tighten this section.",
            "responsible_module": "write",
        }
        for n in range(30)
    ]
    with psycopg.connect(db_url) as conn:
        conn.execute(
            "UPDATE quality_reports SET findings = %s WHERE workspace_id = %s",
            (Jsonb(findings), ws_id),
        )


def _edit_passage_away(page: Page, panel: Locator) -> None:
    """#217: edit the quoted sentence away and save; its finding stays, with no scroll link."""
    page.get_by_role("button", name="Edit text").click()
    body = page.get_by_label("Article body")
    edited = "Revise o mix de lentes por loja."
    body.fill(body.input_value().replace(PASSAGE, edited))
    page.get_by_role("button", name="Save changes").click()
    # #240: the save remounts Draft Studio (new status): editing ends and the Notes tab resets.
    # The remount can land before or after this point, so handle both button states.
    back = page.get_by_role("button", name="Back to reading")
    expect(back.or_(page.get_by_role("button", name="Edit text"))).to_be_visible()
    if back.is_visible():
        back.click()
    # The reading view shows the saved text only after that remount. Use innerText:
    # textContent already holds it while the edit textarea is still in the article.
    expect(page.get_by_role("article")).to_contain_text(edited, use_inner_text=True)
    findings_tab = panel.get_by_role("tab", name="Findings")
    findings_tab.click()
    expect(findings_tab).to_have_attribute("aria-selected", "true")
    lost = panel.get_by_role("listitem").filter(has_text="Say which catalogue")
    expect(lost.get_by_text("Not found in the text")).to_be_visible()
    expect(lost.get_by_role("button", name="Show in text")).to_have_count(0)


def _assert_wheel_stays_in_panel(wide: Page, panel: Locator) -> None:
    # #257: wheel with the page pinned but still able to scroll down, and the panel at its top:
    # a leaked wheel moves the page, a kept one grows only the panel. The page scrolls to where
    # the panel pins under the header, which moves with the height of the decision bar.
    panel.evaluate(
        "el => { window.scrollTo({top: el.parentElement.getBoundingClientRect().top + scrollY"
        " - parseFloat(getComputedStyle(el).top), behavior: 'instant'}); el.scrollTop = 0; }"
    )
    wide.wait_for_function(
        "el => el.scrollTop === 0 && el.getBoundingClientRect().bottom <= window.innerHeight",
        arg=panel.element_handle(),
    )
    box = panel.bounding_box()
    assert box is not None
    scroll_y = wide.evaluate("window.scrollY")
    assert scroll_y > 0 and wide.evaluate(
        "window.scrollY + window.innerHeight < document.documentElement.scrollHeight"
    )
    title = wide.get_by_role("heading", level=1).first.bounding_box()
    # Scrolling over the panel scrolls the panel, not the text beside it.
    wide.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
    wide.mouse.wheel(0, 200)
    wide.wait_for_function(
        "([el, y]) => el.scrollTop > 0 || window.scrollY !== y",
        arg=[panel.element_handle(), scroll_y],
    )
    assert wide.evaluate("window.scrollY") == scroll_y
    assert panel.evaluate("el => el.scrollTop") > 0
    assert wide.get_by_role("heading", level=1).first.bounding_box() == title


def test_j_studio_m18_06_reading_layout(studio: tuple[str, dict[str, Any]]) -> None:
    """M18-06 S1 (#130): Draft Studio notes panel stays in view; drawer on narrow screens."""
    base, users = studio
    _seed_many_findings(users["db_url"], uuid.UUID(users["workspace_id"]))
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        wide = browser.new_context(
            locale="en-US", viewport={"width": 1440, "height": 900}
        ).new_page()
        _sign_in(wide, base, users["editor"])
        wide.get_by_role("combobox", name=re.compile("^(Language|Idioma)$")).select_option("en-US")
        _nav(wide, "^Drafts$")
        wide.get_by_role("button", name=re.compile("Varejo Optico")).click()
        panel = wide.get_by_role("complementary", name="Notes")
        panel.get_by_role("tab", name="Findings").click()
        first = panel.get_by_role("listitem").filter(has_text="Say which catalogue")
        first.get_by_role("button", name="Show in text").click()
        passage = wide.get_by_role("article").locator("mark.anchor-active")
        expect(passage).to_contain_text(PASSAGE)
        expect(passage).to_be_in_viewport()
        # #217: the marker on the second sentence opens its own finding, not the first.
        wide.get_by_role("article").get_by_role("link", name="Open finding B").click()
        expect(panel.locator("li[aria-current=true]")).to_contain_text("Off brand voice")
        wide.get_by_role("article").get_by_role("link", name="Open finding A").click()
        expect(panel.locator("li[aria-current=true]")).to_contain_text("Say which catalogue")
        assert panel.evaluate("el => el.scrollHeight > el.clientHeight")
        # Before the page scrolls the panel starts below the sticky bar; once it scrolls, it pins.
        # #240: after one scrollTo the page was seen back at the top (suspected: a smooth scroll
        # from the finding links still running). Each poll (one frame) scrolls to the bottom
        # again unless the page is there and the panel fits; pass after 5 such frames in a row.
        wide.wait_for_function(
            "el => { const d = document.documentElement; const r = el.getBoundingClientRect();"
            " const ok = Math.ceil(window.scrollY + window.innerHeight) >= d.scrollHeight"
            " && r.top >= 0 && r.bottom <= window.innerHeight;"
            " if (!ok) window.scrollTo(0, d.scrollHeight);"
            " window.__settled = ok ? (window.__settled || 0) + 1 : 0;"
            " return window.__settled >= 5; }",
            arg=panel.element_handle(),
        )
        box = panel.bounding_box()
        assert box is not None and box["y"] >= 0 and box["y"] + box["height"] <= 900
        _assert_wheel_stays_in_panel(wide, panel)

        _edit_passage_away(wide, panel)

        narrow = browser.new_context(
            locale="en-US", viewport={"width": 390, "height": 844}
        ).new_page()
        _sign_in(narrow, base, users["editor"])
        narrow.goto(wide.url)
        expect(narrow.get_by_role("article")).to_be_visible()
        expect(narrow.get_by_role("complementary")).to_have_count(0)
        notes = narrow.get_by_role("button", name=re.compile(r"^Notes \(\d+\)$"))
        notes.click()
        drawer = narrow.get_by_role("dialog", name="Notes")
        expect(drawer).to_be_visible()
        edge = drawer.bounding_box()
        assert edge is not None
        # Inside the drawer, in its left padding (below the rounded top corner).
        narrow.mouse.click(edge["x"] + 3, edge["y"] + 40)
        expect(drawer).to_be_visible()
        narrow.keyboard.press("Escape")
        expect(drawer).to_be_hidden()
        expect(notes).to_be_focused()
        browser.close()


def test_j_studio_m18_06_send_to_ai_preview(studio: tuple[str, dict[str, Any]]) -> None:
    """M18-06 S3a (#132): a signed-in viewer previews Send to AI but cannot save the result."""
    base, users = studio
    ws_id, draft_url = users["workspace_id"], f"{base}/api/v1/drafts/{users['draft_id']}"
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_context(locale="en-US").new_page()
        _sign_in(page, base, users["viewer"])
        csrf = next(c["value"] for c in page.context.cookies() if c["name"] == "macy_csrf")
        hdrs = {"X-CSRF-Token": csrf}
        action = {"workspace_id": ws_id, "kind": "change_request", "instructions": "Shorter intro"}
        preview = page.request.post(f"{draft_url}/ai-actions/preview", headers=hdrs, data=action)
        accept = page.request.patch(
            draft_url, headers=hdrs, data={"workspace_id": ws_id, "body_md": "AI text"}
        )
        out, accept_status = preview.json(), accept.status
        browser.close()

    assert preview.status == 200
    assert out["prompt_text"].startswith("# Modular Editorial Draft Rewriter")
    assert out["input"]["instructions"] == "Shorter intro"
    assert len(out["base_body_sha256"]) == 64
    assert out["estimate"]["status"] in {"estimated", "unknown"}
    assert accept_status == 403


def _open_varejo_draft(p: Playwright, base: str, email: str) -> tuple[Browser, Page]:
    """Sign in as `email` and open the seeded draft in Draft Studio (English, no motion)."""
    browser = p.chromium.launch(headless=True)
    page = browser.new_page(locale="en-US", reduced_motion="reduce")
    _sign_in(page, base, email)
    page.get_by_role("combobox", name=re.compile("^(Language|Idioma)$")).select_option("en-US")
    _nav(page, "^Drafts$")
    page.get_by_role("button", name=re.compile("Varejo Optico")).click()
    return browser, page


def test_j_studio_m18_06_passage_picker(studio: tuple[str, dict[str, Any]]) -> None:
    """M18-06 S3c (#200): a finding's passage opens Send to AI on Change request for it."""
    base, users = studio
    _seed_many_findings(users["db_url"], uuid.UUID(users["workspace_id"]))
    with sync_playwright() as p:
        browser, page = _open_varejo_draft(p, base, users["editor"])
        panel = page.get_by_role("complementary", name="Notes")
        panel.get_by_role("tab", name="Findings").click()
        first = panel.get_by_role("listitem").filter(has_text="Say which catalogue")
        first.get_by_role("button", name="Change this passage").click()
        dialog = page.get_by_role("dialog", name="Send to AI")
        expect(dialog.get_by_role("region", name="Passage")).to_contain_text(PASSAGE)
        dialog.get_by_label("What should change?").fill("Name the training")
        with page.expect_request(lambda r: r.url.endswith("/ai-actions/preview")) as sent:
            dialog.get_by_role("button", name="Preview prompt").click()
        body = sent.value.post_data_json
        expect(dialog.get_by_role("textbox", name="Prompt")).to_have_value(
            re.compile(re.escape(PASSAGE))
        )
        axe = _serious_axe_violations(page, "Send to AI passage")
        dialog.get_by_role("button", name="Discard").click()
        # A text selection in the article opens the same scoped change request.
        page.evaluate(
            """text => {
                const node = [...document.querySelectorAll("article .reading *")]
                    .flatMap(el => [...el.childNodes])
                    .find(n => n.nodeType === 3 && n.textContent.includes(text));
                const start = node.textContent.indexOf(text);
                const range = document.createRange();
                range.setStart(node, start);
                range.setEnd(node, start + text.length);
                getSelection().removeAllRanges();
                getSelection().addRange(range);
                node.parentElement.dispatchEvent(new MouseEvent("mouseup", { bubbles: true }));
            }""",
            SECOND_PASSAGE,
        )
        page.get_by_role("button", name="Change selected text").click()
        expect(dialog.get_by_role("region", name="Passage")).to_contain_text(SECOND_PASSAGE)
        dialog.get_by_label("What should change?").fill("Shorter")
        with page.expect_request(lambda r: r.url.endswith("/ai-actions/preview")) as picked:
            dialog.get_by_role("button", name="Preview prompt").click()
        selection = picked.value.post_data_json
        browser.close()

    assert body is not None
    assert body["passage"] == {"text": PASSAGE, "occurrence": 0}
    assert selection is not None
    assert selection["passage"] == {"text": SECOND_PASSAGE, "occurrence": 0}
    assert axe == []


def test_j_studio_m18_06_send_to_ai_dialog(studio: tuple[str, dict[str, Any]]) -> None:
    """M18-06 S3b (#132): an editor previews, pastes and accepts; the draft is `draft` again."""
    base, users = studio
    new_body = "# Varejo Optico\n\nAI rewritten line for the store."

    def saved() -> tuple[Any, ...]:
        with psycopg.connect(users["db_url"]) as conn:
            row = conn.execute(
                "SELECT status, revision, payload->>'body_md' FROM drafts WHERE id = %s",
                (users["draft_id"],),
            ).fetchone()
        assert row is not None
        return row

    before = saved()
    with sync_playwright() as p:
        browser, page = _open_varejo_draft(p, base, users["editor"])
        page.get_by_role("button", name="Send to AI").click()
        dialog = page.get_by_role("dialog", name="Send to AI")
        dialog.get_by_role("button", name="Preview prompt").click()
        expect(dialog.get_by_role("textbox", name="Prompt")).to_have_value(
            re.compile("Draft Rewriter")
        )
        axe = _serious_axe_violations(page, "Send to AI dialog")
        dialog.get_by_label("Paste the AI's answer").fill(new_body)
        dialog.get_by_role("button", name="Show changes").click()
        dialog.get_by_role("button", name="Accept changes").click()
        # A hash mismatch with the server preview would keep the dialog open with an alert.
        expect(dialog).to_be_hidden()
        browser.close()
    after = saved()

    assert axe == []
    assert after[2] == new_body
    assert after[0] == "draft"
    assert after[1] == before[1]


def test_j_studio_m18_06_integrated_run(studio: tuple[str, dict[str, Any]]) -> None:
    """M18-06 S4 (#133): an editor runs the integrated AI, sees the diff and accepts it."""
    base, users = studio
    query = (
        "SELECT d.status, d.revision, d.payload->>'body_md',"
        " (SELECT count(*) FROM usage_ledger u WHERE u.workspace_id = d.workspace_id"
        "  AND u.stage = 'write'),"
        " (SELECT e.payload->'ai_action' FROM events e WHERE e.entity_id = d.id"
        "  AND e.type = 'draft.edited' ORDER BY e.occurred_at DESC LIMIT 1)"
        " FROM drafts d WHERE d.id = %s"
    )
    with psycopg.connect(users["db_url"]) as conn:
        owner = conn.execute(
            "SELECT user_id FROM memberships WHERE workspace_id = %s ORDER BY created_at LIMIT 1",
            (users["workspace_id"],),
        ).fetchone()
        assert owner is not None
        db.upsert_workspace_integration(
            conn,
            workspace_id=uuid.UUID(users["workspace_id"]),
            port="llm",
            plugin="fake",
            settings={},
            secrets=None,
            updated_by=owner[0],
        )
        before = conn.execute(query, (users["draft_id"],)).fetchone()
    assert before is not None

    with sync_playwright() as p:
        browser, page = _open_varejo_draft(p, base, users["editor"])
        page.get_by_role("button", name="Send to AI").click()
        dialog = page.get_by_role("dialog", name="Send to AI")
        dialog.get_by_role("radio", name=re.compile("Integrated")).check()
        dialog.get_by_role("button", name="Preview prompt").click()
        expect(dialog.get_by_text(re.compile("not tracked"))).to_be_visible()
        dialog.get_by_role("checkbox", name="Send without an estimate").check()
        dialog.get_by_role("button", name="Run now").click()
        expect(dialog.get_by_role("region", name="Changes")).to_be_visible()
        axe = _serious_axe_violations(page, "Send to AI integrated proposal")
        dialog.get_by_role("button", name="Accept changes").click()
        expect(dialog).to_be_hidden()
        browser.close()
    with psycopg.connect(users["db_url"]) as conn:
        after = conn.execute(query, (users["draft_id"],)).fetchone()
    assert after is not None

    assert axe == []
    assert (after[0], after[1]) == ("draft", before[1])
    assert after[2] != before[2]
    assert after[3] == before[3] + 1
    assert after[4] == {"kind": "improve", "target": "integrated", "unverified": True}


def test_j_studio_m18_06_ai_proposals_inbox(studio: tuple[str, dict[str, Any]]) -> None:
    """M18-06 S15 (#144): chat proposals show with a diff; discard one, accept a stale one."""
    base, users = studio
    with psycopg.connect(users["db_url"]) as conn:
        editor_id = conn.execute(
            "SELECT id FROM users WHERE email = %s", (users["editor"],)
        ).fetchone()
        draft = conn.execute(
            "SELECT revision, payload->>'body_md' FROM drafts WHERE id = %s", (users["draft_id"],)
        ).fetchone()
        assert editor_id is not None
        assert draft is not None
        revision, body = draft
        new_body = f"{body}\n\nA line from the open chat."
        ws_id, draft_id = uuid.UUID(users["workspace_id"]), uuid.UUID(users["draft_id"])
        ids = {}
        for note, sha in (
            ("Discard me", hashlib.sha256(body.encode()).hexdigest()),
            ("Stale one", hashlib.sha256(b"an older body").hexdigest()),
        ):
            ids[note] = services.propose_draft_edit(
                conn,
                workspace_id=ws_id,
                draft_id=draft_id,
                user_id=editor_id[0],
                base_revision=revision,
                base_body_sha256=sha,
                body_md=new_body,
                note=note,
            )["id"]
        conn.commit()

    with sync_playwright() as p:
        browser, page = _open_varejo_draft(p, base, users["editor"])
        inbox = page.get_by_role("region", name=re.compile("AI proposals?"))
        expect(inbox).to_be_visible()
        expect(inbox.get_by_text("Based on an older version")).to_have_count(1)
        axe = _serious_axe_violations(page, "AI proposals inbox")
        inbox.get_by_role("listitem").filter(has_text="Discard me").get_by_role(
            "button", name="Discard"
        ).click()
        expect(inbox.get_by_text("Discard me")).to_have_count(0)
        expect(inbox.get_by_role("button", name="Accept anyway")).to_have_count(1)
        inbox.get_by_role("button", name="Accept anyway").click()
        expect(page.get_by_role("region", name=re.compile("AI proposals?"))).to_have_count(0)
        browser.close()

    with psycopg.connect(users["db_url"]) as conn:
        saved = conn.execute(
            "SELECT status, payload->>'body_md' FROM drafts WHERE id = %s", (users["draft_id"],)
        ).fetchone()
        event = conn.execute(
            "SELECT payload->>'proposal_id' FROM events WHERE entity_id = %s"
            " AND type = 'draft.edited' ORDER BY occurred_at DESC LIMIT 1",
            (users["draft_id"],),
        ).fetchone()
    assert axe == []
    assert saved == ("draft", new_body)
    assert event == (str(ids["Stale one"]),)


@contextlib.contextmanager
def _local_ai_stub(new_body: str) -> Generator[str, None, None]:
    """A loopback OpenAI-compatible server standing in for Ollama; it rewrites the draft body."""
    import json
    import threading
    from http.server import BaseHTTPRequestHandler, HTTPServer

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self) -> None:  # noqa: N802 - http.server API
            sent = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            text = "\n".join(str(m["content"]) for m in sent["messages"])
            draft = json.loads(text.split("Input:\n", 1)[1].rsplit("\n\n", 1)[0])["draft"]
            answer = json.dumps({**draft, "body_md": new_body})
            reply = {
                "id": "stub",
                "object": "chat.completion",
                "created": 0,
                "model": sent["model"],
                "choices": [
                    {
                        "index": 0,
                        "finish_reason": "stop",
                        "message": {"role": "assistant", "content": answer},
                    }
                ],
                "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2},
            }
            raw = json.dumps(reply).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def log_message(self, *_args: Any) -> None:
            return

    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        yield f"http://127.0.0.1:{server.server_port}/v1"
    finally:
        server.shutdown()


def test_j_studio_m18_06_local_run(studio: tuple[str, dict[str, Any]]) -> None:
    """M18-06 S5 (#134): Local AI is off with a reason until an admin sets it, then runs free."""
    base, users = studio
    new_body = "# Local\n\nTexto reescrito pelo modelo local."
    query = (
        "SELECT d.payload->>'body_md',"
        " (SELECT count(*) FROM usage_ledger u WHERE u.workspace_id = d.workspace_id"
        "  AND u.vendor = 'custom' AND u.cost_usd = 0),"
        " (SELECT e.payload->'ai_action' FROM events e WHERE e.entity_id = d.id"
        "  AND e.type = 'draft.edited' ORDER BY e.occurred_at DESC LIMIT 1)"
        " FROM drafts d WHERE d.id = %s"
    )
    with psycopg.connect(users["db_url"]) as conn:
        owner = conn.execute(
            "SELECT user_id FROM memberships WHERE workspace_id = %s ORDER BY created_at LIMIT 1",
            (users["workspace_id"],),
        ).fetchone()
        assert owner is not None
        before = conn.execute(query, (users["draft_id"],)).fetchone()
    assert before is not None

    with sync_playwright() as p, _local_ai_stub(new_body) as stub_url:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page(locale="en-US", reduced_motion="reduce")
        _sign_in(page, base, users["editor"])
        page.get_by_role("combobox", name=re.compile("^(Language|Idioma)$")).select_option("en-US")
        _nav(page, "^Drafts$")
        page.get_by_role("button", name=re.compile("Varejo Optico")).click()
        page.get_by_role("button", name="Send to AI").click()
        dialog = page.get_by_role("dialog", name="Send to AI")
        local = dialog.get_by_role("radio", name=re.compile("Local"))
        expect(local).to_be_disabled()
        expect(dialog.get_by_text("Not set up")).to_be_visible()
        axe_off = _serious_axe_violations(page, "Send to AI local not set up")
        dialog.get_by_role("button", name="Discard").click()

        with psycopg.connect(users["db_url"]) as conn:
            services.save_integration(
                conn,
                workspace_id=uuid.UUID(users["workspace_id"]),
                user_id=owner[0],
                port="llm_local",
                plugin="ollama",
                settings={"base_url": stub_url},
            )
        page.get_by_role("button", name="Back to drafts").click()
        page.get_by_role("button", name=re.compile("Varejo Optico")).click()
        page.get_by_role("button", name="Send to AI").click()
        dialog = page.get_by_role("dialog", name="Send to AI")
        dialog.get_by_role("radio", name=re.compile("Local")).check()
        dialog.get_by_role("button", name="Preview prompt").click()
        dialog.get_by_role("button", name="Run now").click()
        expect(dialog.get_by_role("region", name="Changes")).to_be_visible()
        axe_on = _serious_axe_violations(page, "Send to AI local proposal")
        dialog.get_by_role("button", name="Accept changes").click()
        expect(dialog).to_be_hidden()
        browser.close()
    with psycopg.connect(users["db_url"]) as conn:
        after = conn.execute(query, (users["draft_id"],)).fetchone()
    assert after is not None

    assert (axe_off, axe_on) == ([], [])
    assert after[0] == new_body
    assert after[1] == before[1] + 1
    assert after[2] == {"kind": "improve", "target": "local", "unverified": True}


def _gate1_state(db_url: str, workspace_id: str) -> dict[str, Any]:
    with psycopg.connect(db_url) as conn:
        opps = conn.execute(
            "SELECT id, status, decision_note FROM opportunities "
            "WHERE workspace_id = %s AND run_id = ("
            "  SELECT run_id FROM opportunities WHERE workspace_id = %s AND angle = 'Angle 1')",
            (workspace_id, workspace_id),
        ).fetchall()
        actors = conn.execute(
            "SELECT DISTINCT u.email FROM events e JOIN users u ON u.id = e.actor_user_id "
            "WHERE e.workspace_id = %s AND e.type = 'topic.decided'",
            (workspace_id,),
        ).fetchall()
        approved = [o for o in opps if o[1] == "approved"]
        brief = conn.execute(
            "SELECT payload->>'research_depth' FROM briefs WHERE workspace_id = %s "
            "AND opportunity_id = %s",
            (workspace_id, approved[0][0] if approved else None),
        ).fetchone()
    return {
        "statuses": sorted(o[1] for o in opps),
        "notes": [o[2] for o in approved],
        "actors": [a[0] for a in actors],
        "brief_depth": brief[0] if brief else None,
    }


def test_j_studio_m18_06_gate1_options(studio: tuple[str, dict[str, Any]]) -> None:
    """M18-06 S10 (#139): Gate 1 brief options and note, then Skip the rest with a count confirm."""
    base, users = studio
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_context(locale="en-US").new_page()
        _sign_in(page, base, users["editor"])
        page.get_by_role("combobox", name=re.compile("^(Language|Idioma)$")).select_option("en-US")
        _nav(page, "^Ideas")
        cards = page.locator("[data-idea]")
        expect(cards).to_have_count(3)
        first = cards.first
        first.get_by_text("Brief options and note").click()
        first.get_by_label("Research depth").select_option("deep")
        first.get_by_label("Note").fill("Lead with the numbers")
        with page.expect_response(re.compile(r"/api/v1/ideas/[^/]+/decide$")) as decided:
            first.get_by_role("button", name="Approve with options").click()
        assert decided.value.ok
        expect(cards).to_have_count(2)
        prompts: list[str] = []

        def _accept(dialog: Dialog) -> None:
            prompts.append(dialog.message)
            dialog.accept()

        page.once("dialog", _accept)
        with page.expect_response(re.compile("/api/v1/ideas/reject-rest$")) as skipped:
            page.get_by_role("button", name="Skip the rest (2)").click()
        assert skipped.value.ok
        expect(page.get_by_text("No new ideas waiting right now.")).to_be_visible()
        browser.close()
    assert prompts == [
        "Skip the 2 ideas of this run that still wait for a decision? You cannot undo this."
    ]
    state = _gate1_state(users["db_url"], users["workspace_id"])
    assert state["statuses"] == ["approved", "rejected", "rejected"]
    assert state["notes"] == ["Lead with the numbers"]
    assert state["actors"] == [users["editor"]]
    assert state["brief_depth"] == "deep"


def test_ci_builds_studio_spa_before_python_tests() -> None:
    """CI `test` job builds web/dist so J-STUDIO runs against the real SPA (M15-04)."""
    ci = (ROOT_DIR / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    test_job = ci.split("\n  test:\n", 1)[1].split("\n  web:\n", 1)[0]
    build = test_job.index("npm --prefix web run build")
    assert test_job.index("npm --prefix web ci") < build < test_job.index("run: uv run pytest")


def _check_desk_and_motion(page: Page) -> None:
    for lane in ("Ideas|Ideias", "Your review|Sua revisão", "Ready|Prontos"):
        expect(page.get_by_role("region", name=re.compile(lane))).to_be_visible()
    review = page.get_by_role("region", name=re.compile("Your review|Sua revisão"))
    expect(review.get_by_text("Varejo Optico")).to_be_visible()
    # Reduced motion: navigation never starts a view transition.
    page.evaluate(
        "() => { window.__vt = 0; const vt = document.startViewTransition?.bind(document);"
        " if (vt) document.startViewTransition = (f) => { window.__vt += 1; return vt(f); }; }"
    )
    _nav(page, "^(Ideas|Ideias)")
    assert page.evaluate("() => window.__vt") == 0


def _check_gate1(page: Page) -> None:
    cards = page.locator("[data-idea]")
    expect(cards).to_have_count(3)
    first = cards.first
    first.get_by_text(re.compile("Why this score|Por que esta nota")).click()
    expect(first.get_by_text(re.compile("Novelty|Novidade"))).to_be_visible()
    expect(first.get_by_text("novelty evidence 1")).to_be_visible()
    cards.last.focus()
    page.keyboard.press("s")
    expect(cards).to_have_count(2)
    recommended = page.get_by_role(
        "button", name=re.compile("Approve recommended|Aprovar recomendadas")
    )
    count = int(re.findall(r"\d+", recommended.inner_text())[-1])
    assert count >= 1
    recommended.click()
    expect(cards).to_have_count(2 - count)


def _check_gate2_and_connect(page: Page) -> None:
    _nav(page, "^(Drafts|Rascunhos)$")
    page.get_by_role("button", name=re.compile("Varejo Optico")).click()
    expect(page.get_by_role("article").get_by_role("heading", level=1)).to_be_visible()
    expect(page.get_by_role("button", name=re.compile("^(Publish|Publicar)$"))).to_be_visible()
    page.get_by_role("button", name=re.compile("^(Approve|Aprovar)$")).click()
    expect(page.get_by_text(re.compile("^(Approved|Aprovado)$")).first).to_be_visible()
    _nav(page, "Connect AI|Conectar IA")
    drawer = page.get_by_role("dialog")
    steps = drawer.get_by_role("list", name=re.compile("Steps|Passos")).locator("> li")
    expect(steps).to_have_count(3)
    drawer.get_by_role("button", name=re.compile("^(Copy|Copiar)$")).first.click()
    expect(drawer.get_by_role("status")).to_have_text(re.compile("Copied|Copiado"))
    drawer.get_by_role("button", name=re.compile("Close|Fechar")).click()


def _check_runs_refresh(page: Page, db_url: str, workspace_id: str) -> None:
    _nav(page, "Runs|Execuções")
    page.get_by_role("button", name=re.compile("Run now|Executar agora")).click()
    table = page.get_by_role("table")
    expect(table).to_contain_text(re.compile("Queued|Na fila"))
    with psycopg.connect(db_url) as conn:
        conn.execute(
            "UPDATE runs SET status = 'running' WHERE status = 'queued' AND workspace_id = %s",
            (workspace_id,),
        )
    expect(table).to_contain_text(re.compile("Running|Em execução"), timeout=10_000)


def test_j_studio_reader_desk_journey(studio: tuple[str, dict[str, Any]]) -> None:
    """M17-01 reader desk in a browser: Desk, Gate 1, Gate 2, Connect AI, motion, Runs (#98)."""
    base, users = studio
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(locale="en-US", reduced_motion="reduce")
        context.grant_permissions(["clipboard-read", "clipboard-write"], origin=base)
        page = context.new_page()
        _sign_in(page, base, users["editor"])
        _check_desk_and_motion(page)
        _check_gate1(page)
        _check_gate2_and_connect(page)
        _check_runs_refresh(page, users["db_url"], users["workspace_id"])
        browser.close()


def test_j_studio_m18_03_ux_review_fixes(studio: tuple[str, dict[str, Any]]) -> None:
    """M18-03 (#117): readiness, one path per screen, unsaved Campaign changes, app count."""
    base, users = studio
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_context(locale="en-US").new_page()
        _sign_in(page, base, users["fresh"])
        if page.evaluate("document.documentElement.lang") == "pt-BR":
            page.get_by_role("combobox", name="Idioma").select_option("en-US")
        expect(page.locator("html")).to_have_attribute("lang", "en-US")

        steps = page.get_by_role("list", name="Before your first run").locator("> li")
        expect(steps).to_have_count(5)
        expect(steps.nth(0)).to_contain_text("Not done")
        steps.nth(0).get_by_role("button", name="Add trusted sources").click()
        expect(page).to_have_url(f"{base}/configuracoes/fontes")

        page.reload()
        expect(page.get_by_role("button", name=re.compile("^Trusted Sources"))).to_have_attribute(
            "aria-expanded", "true"
        )
        expect(page.get_by_role("button", name=re.compile("^Connected Apps"))).to_contain_text(
            re.compile(r"\d+ of \d+ verified")
        )

        page.get_by_role("button", name=re.compile("^Campaign")).click()
        expect(page).to_have_url(f"{base}/configuracoes/campanha")
        page.get_by_role("checkbox", name="Monday").check()
        _nav(page, "Home|Início")
        expect(page).to_have_url(f"{base}/")
        page.go_back()
        expect(page.get_by_role("checkbox", name="Monday")).to_be_checked()
        expect(page.get_by_role("status").filter(has_text="Unsaved changes")).to_be_visible()
        browser.close()


def test_j_studio_m18_06_campaign_research(studio: tuple[str, dict[str, Any]]) -> None:
    """M18-06 S11 (#140): Campaign research settings and the live monthly estimate."""
    base, users = studio
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_context(locale="en-US").new_page()
        _sign_in(page, base, users["fresh"])
        page.goto(f"{base}/configuracoes/campanha")
        language = page.get_by_role("combobox", name=re.compile("^(Language|Idioma)$"))
        language.select_option("en-US")
        expect(page.locator("html")).to_have_attribute("lang", "en-US")
        expect(page.get_by_label("Content language")).to_be_visible()
        expect(page.get_by_label("Market")).to_be_visible()
        page.get_by_label("Articles per week").fill("3")
        page.get_by_label("Candidate themes per run").fill("20")
        page.get_by_role("radio", name="Deep").check()
        # 3 x (6.00 + 1.50) x 1.125 image briefs + 10.00 x (20 / 10) x 1.80, from the route
        expect(
            page.get_by_role("status").filter(has_text="Estimated monthly cost")
        ).to_contain_text("Estimated monthly cost: $61.31 (rough guide at fixed rates)")
        browser.close()


def _shared_enabled(db_url: str, source_id: uuid.UUID) -> bool:
    with psycopg.connect(db_url) as conn:
        row = conn.execute("SELECT enabled FROM sources WHERE id = %s", (source_id,)).fetchone()
    assert row is not None
    return bool(row[0])


@pytest.fixture
def pack_source(studio: tuple[str, dict[str, Any]]) -> Iterator[uuid.UUID]:
    """A shared source, removed again because every workspace lists it."""
    with psycopg.connect(studio[1]["db_url"], autocommit=True) as conn:
        row = db.upsert_pack_source(
            conn,
            industry_pack="general",
            name="Pack Desk News",
            domain="pack-desk.example.com",
            url="https://pack-desk.example.com/",
            feed_url=None,
            fetch_mode="site_search",
            tier=2,
            role="news",
            locales=["en-US"],
            topics=[],
        )
        yield row["id"]
        conn.execute("DELETE FROM sources WHERE id = %s", (row["id"],))


def _check_shared_source(page: Page, item: Locator) -> list[str]:
    """A shared source has a switch and a reason, no Edit button; the switch survives a reload."""
    expect(item).to_have_count(1)
    expect(item.get_by_role("button")).to_have_count(0)
    expect(page.get_by_text("Shared sources come with your industry pack.")).to_be_visible()
    box = item.get_by_role("checkbox", name="Use Pack Desk News")
    with page.expect_response(re.compile("/api/v1/admin/sources/[^/]+/enabled$")) as switched:
        box.click()
    assert switched.value.ok
    page.reload()
    expect(box).not_to_be_checked()
    return _serious_axe_violations(page, "Trusted Sources")


def test_j_studio_m18_06_brand_fields_and_check_all(
    studio: tuple[str, dict[str, Any]], pack_source: uuid.UUID
) -> None:
    """M18-06 S16 (#145): every brand field saves, and Sources › Check all lists each source."""
    base, users = studio
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_context(locale="en-US").new_page()
        _sign_in(page, base, users["fresh"])
        page.goto(f"{base}/configuracoes/marca")
        page.get_by_role("combobox", name=re.compile("^(Language|Idioma)$")).select_option("en-US")
        page.get_by_label("Voice").fill("Plain and warm")
        page.get_by_label("Positioning").fill("Help small shops sell online")
        page.get_by_label("Brand name").fill("Desk Co")
        page.get_by_label("Call-to-action rules (one per line)").fill("One CTA per post")
        with page.expect_response(re.compile("/api/v1/admin/brand$")) as saved:
            page.get_by_role("button", name="Save brand").click()
        assert saved.value.ok
        page.goto(f"{base}/configuracoes/fontes")
        page.get_by_label("Source name").fill("Desk Search")
        page.get_by_label("Address", exact=True).fill("https://search-desk.example.com/")
        page.get_by_label("How Macy reads it").select_option("site_search")
        page.get_by_role("button", name="Save source").click()
        listed = page.get_by_role("list", name="Trusted sources").get_by_role("listitem")
        expect(listed.filter(has_text="Desk Search")).to_have_count(1)
        axe = _check_shared_source(page, listed.filter(has_text="Pack Desk News"))
        with page.expect_response(re.compile("/api/v1/admin/sources/verify$")) as checked:
            page.get_by_role("button", name="Check all").click()
        assert checked.value.ok
        results = page.get_by_role("list", name="Check results").get_by_role("listitem")
        expect(results).to_have_count(listed.count())
        expect(results.filter(has_text=re.compile("^Desk Search: "))).to_have_count(1)
        expect(results.filter(has_text="Pack Desk News")).to_contain_text("switched off")
        browser.close()
    assert axe == []
    assert _shared_enabled(users["db_url"], pack_source) is True
    with psycopg.connect(users["db_url"]) as conn:
        row = conn.execute(
            "SELECT b.payload FROM brand_profiles b JOIN memberships m "
            "ON m.workspace_id = b.workspace_id JOIN users u ON u.id = m.user_id "
            "WHERE u.email = %s AND b.is_current",
            (users["fresh"],),
        ).fetchone()
    assert row is not None
    assert (row[0]["brand_name"], row[0]["cta_rules"]) == ("Desk Co", ["One CTA per post"])


def _check_connect_ai_modal(page: Page, base: str) -> None:
    _nav(page, "^SEO$")
    page.get_by_label("Page address").fill("https://example.com/keep-me")
    _nav(page, "Connect AI")
    dialog = page.get_by_role("dialog")
    expect(dialog).to_be_visible()
    assert page.evaluate("Boolean(document.activeElement?.closest('dialog'))")
    expect(dialog.get_by_role("note")).to_contain_text("cannot reach localhost")
    page.keyboard.press("Escape")
    expect(dialog).to_be_hidden()
    expect(page).to_have_url(f"{base}/seo")
    expect(page.get_by_label("Page address")).to_have_value("https://example.com/keep-me")
    _nav(page, "Connect AI")
    page.mouse.click(10, 400)  # the dimmed backdrop, left of the panel
    expect(page.get_by_role("dialog")).to_be_hidden()


def test_j_studio_m18_04_feedback_and_clarity(studio: tuple[str, dict[str, Any]]) -> None:
    """M18-04 (#124): Connect AI modal, short menu, language menu, form feedback, switches."""
    base, users = studio
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_context(locale="en-US").new_page()
        _sign_in(page, base, users["editor"])
        language = page.get_by_role("combobox", name=re.compile("^(Language|Idioma)$"))
        language.select_option("en-US")
        nav = page.get_by_role("navigation")
        for label in ("Home", "Ideas", "Drafts", "SEO"):
            expect(nav.get_by_role("button", name=re.compile(f"^{label}"))).to_be_visible()
        _check_connect_ai_modal(page, base)

        owner = browser.new_context(locale="en-US").new_page()
        _sign_in(owner, base, users["fresh"])
        owner.get_by_role("combobox", name=re.compile("^(Language|Idioma)$")).select_option("en-US")
        _nav(owner, "^Ideas")
        owner.get_by_role("button", name="Go to Runs").click()
        expect(owner).to_have_url(f"{base}/execucoes")

        owner.goto(f"{base}/configuracoes/campanha")
        expect(owner.get_by_text("Pick at least one day.")).to_be_visible()
        owner.goto(f"{base}/configuracoes/fontes")
        owner.get_by_role("button", name="Save source").click()
        expect(owner.get_by_label("Source name")).to_have_attribute("aria-invalid", "true")
        expect(owner.get_by_text("Enter a name.")).to_be_visible()
        owner.goto(f"{base}/configuracoes/recursos")
        owner.get_by_role("switch", name=re.compile("SEO")).click()
        expect(owner.get_by_role("status").filter(has_text="Turned on")).to_be_visible()
        browser.close()


def test_j_studio_m18_06_import_draft(studio: tuple[str, dict[str, Any]]) -> None:
    """M18-06 S14 (#143): an editor imports Markdown; it opens in Draft Studio, not approved."""
    base, users = studio
    body = "# Caixa sem retrabalho no varejo\n\n" + "Conferir o caixa todo dia evita erros. " * 40
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page(locale="en-US")
        _sign_in(page, base, users["editor"])
        page.get_by_role("combobox", name=re.compile("^(Language|Idioma)$")).select_option("en-US")
        _nav(page, "^Drafts$")
        page.get_by_role("button", name="Import draft").click()
        page.get_by_label("Draft in Markdown").fill(body)
        page.get_by_role("button", name="Import", exact=True).click()
        expect(
            page.get_by_role("heading", name="Caixa sem retrabalho no varejo").first
        ).to_be_visible()
        expect(page.get_by_role("button", name="Back to drafts")).to_be_visible()
        browser.close()
    with psycopg.connect(users["db_url"]) as conn, conn.cursor() as cur:
        cur.execute(
            "SELECT status FROM drafts WHERE workspace_id = %s AND prompt_version = %s",
            (users["workspace_id"], "external-import:v1"),
        )
        statuses = [row[0] for row in cur.fetchall()]
    assert len(statuses) == 1
    assert statuses[0] in ("pass", "revision", "reject")  # a Gate 2 verdict, never approved


def test_j_studio_m18_06_published_posts(studio: tuple[str, dict[str, Any]]) -> None:
    """M18-06 S13 (#142): Home step opens Published posts; a private sitemap is refused plainly."""
    base, users = studio
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_context(locale="en-US").new_page()
        _sign_in(page, base, users["fresh"])
        if page.evaluate("document.documentElement.lang") == "pt-BR":
            page.get_by_role("combobox", name="Idioma").select_option("en-US")
        page.get_by_role("button", name="Import your published posts").click()
        expect(page).to_have_url(f"{base}/configuracoes/publicados")
        expect(page.get_by_text("No published posts yet.")).to_be_visible()
        page.get_by_label("Sitemap address").fill("https://10.0.0.5/sitemap.xml")
        page.get_by_role("button", name="Import sitemap").click()
        expect(page.get_by_role("alert")).to_contain_text("Macy cannot fetch that address.")
        expect(page.get_by_text("No published posts yet.")).to_be_visible()
        browser.close()


def test_j_studio_m18_06_run_options_and_rerun(studio: tuple[str, dict[str, Any]]) -> None:
    """M18-06 S12 (#141): Run with options, then Re-run a failed run's stage from Runs."""
    base, users = studio
    db_url, ws_id = users["db_url"], users["workspace_id"]
    with psycopg.connect(db_url) as conn:  # the seed's queued run would block a new one (409)
        conn.execute(
            "UPDATE runs SET status = 'completed' WHERE status = 'queued' AND workspace_id = %s",
            (ws_id,),
        )
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_context(locale="en-US").new_page()
        _sign_in(page, base, users["editor"])
        page.get_by_role("combobox", name=re.compile("^(Language|Idioma)$")).select_option("en-US")
        _nav(page, "^Runs")
        page.get_by_text("Run options").click()
        page.get_by_label("Ideas to find").fill("12")
        page.get_by_label("Research depth").select_option("deep")
        page.get_by_label("Days to look back").fill("14")
        with page.expect_response(re.compile("/api/v1/runs$")) as started:
            page.get_by_role("button", name="Run with options").click()
        assert started.value.status == 201
        table = page.get_by_role("table")
        expect(table).to_contain_text("Queued")
        with psycopg.connect(db_url) as conn:
            snap = conn.execute(
                "SELECT e.payload FROM events e JOIN runs r ON r.id = e.entity_id "
                "WHERE e.workspace_id = %s AND e.type = 'run.config_snapshot' "
                "AND r.status = 'queued'",
                (ws_id,),
            ).fetchone()
            conn.execute(
                "UPDATE runs SET status = 'failed', stage = 'score' "
                "WHERE status = 'queued' AND workspace_id = %s",
                (ws_id,),
            )
        assert snap == ({"candidate_themes_count": 12, "research_depth": "deep"},)
        rerun = page.get_by_role("button", name="Re-run scoring")
        expect(rerun).to_be_visible(timeout=10_000)
        with page.expect_response(re.compile("/rerun$"), timeout=60_000) as rerun_done:
            rerun.click()
        assert rerun_done.value.ok
        expect(rerun).to_be_hidden()
        browser.close()


def test_j_studio_m18_06_brief_panel(studio: tuple[str, dict[str, Any]]) -> None:
    """M18-06 S9 (#138): view the brief in Draft Studio, regenerate it deep, keep version 1."""
    base, users = studio
    count = "SELECT count(*), max(version) FROM briefs WHERE workspace_id = %s"
    keywords = [
        {
            "keyword": "lentes de contato",
            "search_volume": 12400,
            "is_estimate": False,
            "source": "gsc",
        },
        {
            "keyword": "oculos de grau",
            "search_volume": 150,
            "is_estimate": True,
            "source": "autocomplete",
        },
    ]
    with psycopg.connect(users["db_url"]) as conn:
        conn.execute(
            "UPDATE briefs SET keywords = %s WHERE workspace_id = %s",
            (Jsonb(keywords), users["workspace_id"]),
        )
        before = conn.execute(count, (users["workspace_id"],)).fetchone()
    assert before is not None

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page(locale="en-US", reduced_motion="reduce")
        _sign_in(page, base, users["editor"])
        page.get_by_role("combobox", name=re.compile("^(Language|Idioma)$")).select_option("en-US")
        _nav(page, "^Drafts$")
        page.get_by_role("button", name=re.compile("Varejo Optico")).click()
        panel = page.get_by_role("complementary", name="Notes")
        panel.get_by_role("tab", name="Brief").click()
        expect(panel.get_by_text(f"Version {before[1]} of {before[1]}")).to_be_visible()
        table = panel.get_by_role("table", name="Keywords")
        expect(table).to_contain_text("Search Console")
        expect(table).to_contain_text("12,400 impressions (28 days)")
        expect(table).to_contain_text("Autocomplete")
        expect(table).to_contain_text("150 estimate")
        panel.get_by_label("Research depth").select_option("deep")
        panel.get_by_role("button", name="Regenerate").click()
        expect(panel.get_by_text("Search costs are not included in this estimate.")).to_be_visible()
        axe = _serious_axe_violations(page, "Brief panel")
        expect(panel.get_by_text(re.compile("Estimated cost: about"))).to_be_visible()
        panel.get_by_role("button", name="Create new version").click()
        expect(panel.get_by_text(f"Version {before[1] + 1} of {before[1] + 1}")).to_be_visible()
        browser.close()

    with psycopg.connect(users["db_url"]) as conn:
        after = conn.execute(count, (users["workspace_id"],)).fetchone()
    assert axe == []
    assert after == (
        before[0] + 1,
        before[1] + 1,
    )  # version 1 stays; the journey's workspace is its own


def test_j_studio_m18_06_brief_panel_viewer(studio: tuple[str, dict[str, Any]]) -> None:
    """A viewer reads the brief; every control is disabled and the reason is on screen."""
    base, users = studio
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page(locale="en-US", reduced_motion="reduce")
        _sign_in(page, base, users["viewer"])
        page.get_by_role("combobox", name=re.compile("^(Language|Idioma)$")).select_option("en-US")
        _nav(page, "^Drafts$")
        page.get_by_role("button", name=re.compile("Varejo Optico")).click()
        panel = page.get_by_role("complementary", name="Notes")
        panel.get_by_role("tab", name="Brief").click()
        expect(panel.get_by_role("button", name="Regenerate")).to_be_disabled()
        expect(panel.get_by_role("button", name="Write draft")).to_be_disabled()
        expect(panel.get_by_text("Viewers cannot change the brief.")).to_be_visible()
        browser.close()


def test_j_studio_brief_unknown_format(studio: tuple[str, dict[str, Any]]) -> None:
    """#329: a brief with an unknown format is regenerated with an installed one."""
    base, users = studio
    latest = (
        "SELECT id, payload->>'format', version FROM briefs WHERE workspace_id = %s "
        "ORDER BY version DESC LIMIT 1"
    )
    set_format = (
        "UPDATE briefs SET payload = jsonb_set(payload, '{format}', to_jsonb(%s::text)) "
        "WHERE id = %s"
    )
    with psycopg.connect(users["db_url"]) as conn:
        before = conn.execute(latest, (users["workspace_id"],)).fetchone()
        assert before is not None
        conn.execute(set_format, ("blogg", before[0]))

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            page = browser.new_page(locale="en-US", reduced_motion="reduce")
            _sign_in(page, base, users["editor"])
            page.get_by_role("combobox", name=re.compile("^(Language|Idioma)$")).select_option(
                "en-US"
            )
            _nav(page, "^Drafts$")
            page.get_by_role("button", name=re.compile("Varejo Optico")).click()
            panel = page.get_by_role("complementary", name="Notes")
            panel.get_by_role("tab", name="Brief").click()
            expect(panel.get_by_role("button", name="Regenerate")).to_be_disabled()
            axe = _serious_axe_violations(page, "Brief with an unknown format")
            panel.get_by_label("Format").select_option("blog-short")
            panel.get_by_role("button", name="Regenerate").click()
            panel.get_by_role("button", name="Create new version").click()
            expect(panel.get_by_text(f"Version {before[2] + 1} of {before[2] + 1}")).to_be_visible()
            expect(panel.get_by_label("Format")).to_have_count(0)
            browser.close()
        with psycopg.connect(users["db_url"]) as conn:
            after = conn.execute(latest, (users["workspace_id"],)).fetchone()
    finally:
        with psycopg.connect(users["db_url"]) as conn:
            conn.execute(
                "DELETE FROM briefs WHERE workspace_id = %s AND version > %s",
                (users["workspace_id"], before[2]),
            )
            conn.execute(set_format, (before[1], before[0]))
    assert axe == []
    assert after is not None
    assert after[1:] == ("blog-short", before[2] + 1)


def _add_image_slots(users: dict[str, Any]) -> None:
    """Gives the seeded draft a hero, an inline slot with its marker and a social slot."""
    slots = [
        {"id": "hero", "purpose": "hero", "prompt": "Shop front at dawn", "alt_text": "Shop front"},
        {"id": "chart", "purpose": "inline", "prompt": "Sales chart", "alt_text": "Bars rise"},
        {"id": "share", "purpose": "social", "prompt": "Square card", "alt_text": "Share card"},
    ]
    with psycopg.connect(users["db_url"]) as conn:
        conn.execute(
            "UPDATE drafts SET payload = jsonb_set(payload || %s, '{body_md}',"
            " to_jsonb((payload->>'body_md') || %s::text)) WHERE id = %s",
            (Jsonb({"image_slots": slots}), "\n\n<!-- macy:image chart -->\n", users["draft_id"]),
        )
        conn.commit()


def test_j_studio_m18_06_image_slots(studio: tuple[str, dict[str, Any]]) -> None:
    """M18-06 S8b (#137): an editor delivers a hero image on a `pass` draft; Gate 2 state stays.

    Needs real DNS: the server resolves the host of the asset URL (SSRF check).
    """
    base, users = studio
    url = "https://example.com/hero.webp"
    _add_image_slots(users)

    def saved() -> tuple[Any, ...]:
        with psycopg.connect(users["db_url"]) as conn:
            row = conn.execute(
                "SELECT status, payload->'image_slots'->0->>'asset_url' FROM drafts WHERE id = %s",
                (users["draft_id"],),
            ).fetchone()
        assert row is not None
        return row

    status = saved()[0]
    with sync_playwright() as p:
        browser, page = _open_varejo_draft(p, base, users["editor"])
        hero = page.get_by_role("region", name="Image slot: hero")
        expect(hero).to_be_visible()
        expect(page.get_by_role("region", name="Image slot: chart")).to_be_visible()
        publish = page.get_by_role("button", name="Publish", exact=True)
        bar = publish.locator("xpath=ancestor::div[contains(@class,'sticky')][1]")
        page.set_viewport_size({"width": 375, "height": 800})
        before = bar.bounding_box()
        hero.get_by_label("Asset delivered (https address)").fill(url)
        # #325: unsaved slot text blocks Publish, keeps the bar size and asks before leaving.
        expect(page.get_by_text("Save or discard your changes first.")).to_be_visible()
        expect(publish).to_be_disabled()
        after = bar.bounding_box()
        assert before is not None and after is not None
        assert (after["width"], after["height"]) == (before["width"], before["height"])
        page.set_viewport_size({"width": 1280, "height": 720})
        page.once("dialog", lambda dialog: dialog.dismiss())
        _nav(page, "^Home$")
        expect(hero.get_by_label("Asset delivered (https address)")).to_have_value(url)
        hero.get_by_role("button", name="Save asset").click()
        expect(hero.get_by_text("Asset delivered", exact=True)).to_be_visible()
        page.get_by_role("tab", name="Images").click()
        expect(page.get_by_text("3 image slots")).to_be_visible()
        expect(page.get_by_role("region", name="Image slot: share")).to_be_visible()
        axe = _serious_axe_violations(page, "Image slots")
        browser.close()

    assert axe == []
    assert saved() == (status, url)


def test_j_studio_m18_06_image_prompt(studio: tuple[str, dict[str, Any]]) -> None:
    """M18-06 S8c (#211): an editor sends a slot to the open chat and accepts the new prompt."""
    base, users = studio
    new_prompt = "Flat bar chart of monthly store sales, teal bars"
    _add_image_slots(users)

    def saved() -> tuple[Any, ...]:
        with psycopg.connect(users["db_url"]) as conn:
            row = conn.execute(
                "SELECT status, payload->'image_slots'->1->>'prompt' FROM drafts WHERE id = %s",
                (users["draft_id"],),
            ).fetchone()
        assert row is not None
        return row

    with sync_playwright() as p:
        browser, page = _open_varejo_draft(p, base, users["editor"])
        chart = page.get_by_role("region", name="Image slot: chart")
        ask = chart.get_by_role("button", name="Send to AI")
        expect(ask).to_be_enabled()
        ask.click()
        dialog = page.get_by_role("dialog", name="Send to AI")
        expect(dialog.get_by_text("For image slot: chart")).to_be_visible()
        dialog.get_by_role("button", name="Preview prompt").click()
        expect(dialog.get_by_role("textbox", name="Prompt")).to_have_value(
            re.compile("Sales chart")
        )
        axe = _serious_axe_violations(page, "Send to AI image prompt")
        dialog.get_by_label("Paste the AI's answer").fill(new_prompt)
        dialog.get_by_role("button", name="Show changes").click()
        dialog.get_by_role("button", name="Accept changes").click()
        expect(dialog).to_be_hidden()
        expect(chart.get_by_text(new_prompt)).to_be_visible()
        browser.close()

    assert axe == []
    assert saved() == ("draft", new_prompt)


def test_j_studio_workspace_tabs(studio: tuple[str, dict[str, Any]]) -> None:
    """#274: workspace tabs, per-workspace colour in Settings, reload memory, and axe."""
    base, users = studio
    slug = f"zulu-{uuid.uuid4().hex[:8]}"
    with psycopg.connect(users["db_url"]) as conn:
        services.create_workspace(conn, slug=slug, name="Zulu Desk")
        services.add_workspace_owner(conn, workspace_slug=slug, email=users["editor"])
        conn.commit()

    found: list[str] = []
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page(locale="en-US", reduced_motion="reduce")
        _sign_in(page, base, users["editor"])
        page.get_by_role("combobox", name=re.compile("^(Language|Idioma)$")).select_option("en-US")

        ws_nav = page.get_by_role("navigation", name="Workspace")
        expect(ws_nav.get_by_role("button")).to_have_count(2)
        ws_nav.get_by_role("button", name="Zulu Desk").click()
        expect(ws_nav.get_by_role("button", name="Zulu Desk")).to_have_attribute(
            "aria-current", "true"
        )
        found += _serious_axe_violations(page, "Workspace tabs Desk")

        _nav(page, "^Settings$")
        page.get_by_role("button", name=re.compile("^Workspace colour")).click()
        page.get_by_role("radio", name="Teal").check()
        page.get_by_role("button", name="Save colour").click()
        expect(page.get_by_role("status")).to_contain_text("Colour saved")
        found += _serious_axe_violations(page, "Workspace colour settings")

        page.reload()
        ws_nav = page.get_by_role("navigation", name="Workspace")
        expect(ws_nav.get_by_role("button", name="Zulu Desk")).to_have_attribute(
            "aria-current", "true"
        )
        expect(page.get_by_test_id("workspace-bar")).to_have_attribute(
            "style", re.compile(r"#0f766e", re.IGNORECASE)
        )

        page.route("**/api/v1/home?*", lambda route: route.abort())
        ws_nav.get_by_role("button").filter(has_not_text="Zulu Desk").click()
        expect(page.get_by_role("alert")).to_contain_text("Could not open")
        page.unroute("**/api/v1/home?*")
        page.get_by_role("button", name="Try again").click()
        expect(page.get_by_role("alert")).to_have_count(0)
        browser.close()

    assert found == []


def _check_kept_brand_and_banner(
    page: Page, base: str, campaign: re.Pattern[str], unavailable: Callable[[Route], None]
) -> None:
    """A saved brand stays when the campaign fails, and the panel and banner alerts differ."""
    ideas = re.compile(r"/api/v1/ideas(\?|$)")
    language = page.get_by_role("combobox", name=re.compile("^(Language|Idioma)$"))
    alerts = page.get_by_role("alert")

    # A saved brand must stay on screen when a later request fails.
    page.goto(f"{base}/configuracoes/marca")
    language.select_option("en-US")
    voice = page.get_by_role("textbox", name="Voice", exact=True)
    voice.fill("Plain and warm")
    page.get_by_label("Positioning").fill("Help small shops sell online")
    with page.expect_response(re.compile("/api/v1/admin/brand$")) as saved:
        page.get_by_role("button", name="Save brand").click()
    assert saved.value.ok

    page.route(campaign, unavailable)
    page.goto(f"{base}/configuracoes/marca")
    expect(voice).to_have_value("Plain and warm")

    # The panel alert and the top banner are two alerts with different text.
    page.route(ideas, unavailable)
    page.goto(f"{base}/configuracoes/campanha")
    expect(alerts.filter(has_text="The campaign of ")).to_have_count(1)
    expect(alerts.filter(has_text="Some of ")).to_have_count(1)
    page.unroute(ideas, unavailable)


def _check_sources_and_refused_save(
    page: Page, base: str, brand: re.Pattern[str], unavailable: Callable[[Route], None]
) -> None:
    """Sources that did not load show no form, and a refused save keeps the typed text."""
    # The failed reload replaced the form that had focus (#307).
    expect(page.get_by_role("button", name="Try again")).to_be_focused()
    sources = re.compile(r"/api/v1/sources(\?|$)")
    language = page.get_by_role("combobox", name=re.compile("^(Language|Idioma)$"))
    alerts = page.get_by_role("alert")

    page.route(sources, unavailable)
    page.goto(f"{base}/configuracoes/fontes")
    language.select_option("en-US")
    expect(alerts.filter(has_text="The trusted sources of ")).to_be_visible()
    expect(page.get_by_role("button", name="Save source")).to_have_count(0)
    page.unroute(sources, unavailable)

    page.unroute(brand)
    page.route(
        re.compile(r"/api/v1/admin/brand$"),
        lambda route: route.fulfill(
            status=400, content_type="application/json", body='{"code":"VALIDATION_ERROR"}'
        ),
    )
    page.goto(f"{base}/configuracoes/marca")
    language.select_option("en-US")
    voice = page.get_by_role("textbox", name="Voice", exact=True)
    voice.fill("Typed but refused")
    page.get_by_role("button", name="Save brand").click()
    expect(alerts).to_have_count(1)
    expect(voice).to_have_value("Typed but refused")
    page.unroute(re.compile(r"/api/v1/admin/brand$"))
    page.route(brand, unavailable)


def _down(route: Route) -> None:
    """Fake a failed read; writes reach the real app."""
    if route.request.method != "GET":
        route.continue_()
        return
    route.fulfill(status=503, content_type="application/json", body='{"code":"UNAVAILABLE"}')


def _reply(body: object, status: int = 200) -> Callable[[Route], None]:
    return lambda route: route.fulfill(
        status=status, content_type="application/json", body=json.dumps(body)
    )


def _api(path: str) -> re.Pattern[str]:
    return re.compile(rf"/api/v1/{path}(\?|$)")


def _check_failed_reads(page: Page, base: str) -> None:
    """Home lanes, the checklist and one settings panel."""
    alerts = page.get_by_role("alert")
    # Home lanes and checklist.
    page.route(_api("drafts"), _down)
    page.goto(f"{base}/")
    expect(page.get_by_text(re.compile("^The drafts of .* did not load")).first).to_be_visible()
    expect(page.get_by_text("Nothing being written.")).to_have_count(0)
    page.unroute_all()
    page.route(_api("sources"), _down)
    page.goto(f"{base}/")
    expect(alerts.filter(has_text="The trusted sources of ")).to_be_visible()
    page.unroute_all()

    # One settings panel fails; the others still load.
    page.route(_api("webhooks"), _down)
    page.goto(f"{base}/configuracoes/webhooks")
    expect(alerts.filter(has_text="The webhooks of ")).to_be_visible()
    page.get_by_role("button", name=re.compile("^Features and team")).click()
    expect(page.get_by_role("switch", name="Editorial Pipeline")).to_be_visible()
    page.unroute_all()


def _check_failed_draft_actions(page: Page, base: str) -> None:
    """A draft that does not open, and a publish that fails."""
    alerts = page.get_by_role("alert")
    # A draft that does not open.
    draft_id = str(uuid.uuid4())
    listed = {"items": [{"id": draft_id, "status": "approved", "payload": {"title": "Shade"}}]}
    gone = {"code": "NOT_FOUND", "user_message": "That draft is gone"}
    page.route(_api("drafts"), _reply(listed))
    page.route(_api(f"drafts/{draft_id}"), _reply(gone, 404))
    page.goto(f"{base}/")
    page.get_by_role("button", name=re.compile("Shade")).click()
    expect(alerts.filter(has_text="The draft did not open: That draft is gone")).to_be_visible()

    # A publish that fails.
    draft = {
        "id": draft_id,
        "revision": 1,
        "status": "approved",
        "slug": "shade",
        "title": "Shade",
        "meta_description": "",
        "body_md": "Text.",
    }
    page.unroute(_api(f"drafts/{draft_id}"))
    page.route(
        _api(f"drafts/{draft_id}"),
        _reply(
            {
                "draft": draft,
                "claims": [],
                "checklist": {"verdict": "pass", "score": 90, "checks": {}, "findings": []},
                "publication": None,
                "has_publisher": True,
            }
        ),
    )
    page.route(_api(f"drafts/{draft_id}/ai-proposals"), _reply({"proposals": []}))
    page.route(_api(f"drafts/{draft_id}/publish"), _reply({"status": "failed", "error": "Refused"}))
    page.get_by_role("button", name=re.compile("Shade")).click()
    page.get_by_role("button", name="Publish", exact=True).click()
    page.get_by_role("button", name="Yes, publish").click()
    expect(alerts.filter(has_text="Publishing failed: Refused")).to_be_visible()
    page.unroute_all()


def _check_run_reason_and_preset(page: Page, base: str) -> None:
    """A blocked run, a preset on the chosen app, and Portuguese."""
    alerts = page.get_by_role("alert")
    # A blocked run says why.
    run = {"id": "r-1", "trigger": "manual", "stage": "research", "cost_usd": "0"}
    blocked = {**run, "created_at": "2026-12-01T00:00:00Z", "status": "blocked"}
    page.route(_api("runs"), _reply({"items": [{**blocked, "blocked_reason": "cap_reached"}]}))
    page.goto(f"{base}/execucoes")
    expect(page.get_by_text("The cost limit of the run was reached.")).to_be_visible()
    page.unroute_all()

    # A preset that changes the chosen app changes its form.
    applied: list[bool] = []
    field = {"name": "model", "title": "Model", "widget": "text", "is_secret": False}
    fields = [{**field, "default": "", "options": None}]
    ports = {"llm": [{"plugin": "first", "fields": fields}, {"plugin": "second", "fields": fields}]}
    presets = [{"name": "p", "label": "Preset P", "description": "d", "ports": {}}]

    def apps(route: Route) -> None:
        plugin, model = ("second", "new-model") if applied else ("first", "old-model")
        item = {"port": "llm", "plugin": plugin, "settings": {"model": model}, "secret_set": {}}
        _reply({"items": [{**item, "last_test_ok": None}], "ports": ports, "presets": presets})(
            route
        )

    def preset(route: Route) -> None:
        applied.append(True)
        _reply({})(route)

    page.route(_api("integrations"), apps)
    page.route(_api("admin/integrations/preset"), preset)
    page.goto(f"{base}/configuracoes/apps")
    model = page.get_by_role("textbox", name="Model")
    expect(model).to_have_value("old-model")
    page.get_by_role("button", name="Apply preset").click()
    expect(model).to_have_value("new-model")
    page.unroute_all()

    # Portuguese.
    page.route(_api("runs"), _down)
    page.goto(f"{base}/execucoes")
    page.get_by_role("combobox", name=re.compile("^(Language|Idioma)$")).select_option("pt-BR")
    expect(alerts.filter(has_text="As execuções de ")).to_be_visible()
    page.unroute_all()


def test_j_studio_feedback_and_roles(studio: tuple[str, dict[str, Any]]) -> None:
    """#307, #309: a failed action or load says so, and a viewer cannot decide ideas."""
    base, users = studio
    runs = re.compile(r"/api/v1/runs(\?|$)")

    def unavailable(route: Route) -> None:
        route.fulfill(status=503, content_type="application/json", body='{"code":"UNAVAILABLE"}')

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page(locale="en-US")
        _sign_in(page, base, users["fresh"])
        page.get_by_role("combobox", name=re.compile("^(Language|Idioma)$")).select_option("en-US")
        page.get_by_role("button", name="Run now").click()
        alerts = page.get_by_role("alert")
        expect(alerts.filter(has_text="The run did not start: ")).to_be_visible()

        page.route(runs, unavailable)
        page.goto(f"{base}/execucoes")
        expect(alerts.filter(has_text="The runs of ")).to_be_visible()
        expect(page.get_by_text("No runs yet.")).to_have_count(0)
        page.unroute(runs, unavailable)
        page.get_by_role("button", name="Try again").click()
        expect(page.get_by_text("No runs yet.")).to_be_visible()
        _check_failed_reads(page, base)
        _check_failed_draft_actions(page, base)
        _check_run_reason_and_preset(page, base)

        viewer = browser.new_page(locale="en-US")
        _sign_in(viewer, base, users["viewer"])
        language = viewer.get_by_role("combobox", name=re.compile("^(Language|Idioma)$"))
        language.select_option("en-US")
        for name in ("Approve", "Skip"):
            button = viewer.get_by_role("button", name=name, exact=True).first
            expect(button).to_be_disabled()
            expect(button).to_have_attribute("title", re.compile("decides ideas"))
        language.select_option("pt-BR")
        approve = viewer.get_by_role("button", name="Aprovar", exact=True).first
        expect(approve).to_have_attribute("title", re.compile("decide as ideias"))
        # #309: Draft Studio says why a viewer cannot act, and disables every action.
        language.select_option("en-US")
        _nav(viewer, "^Drafts$")
        viewer.get_by_role("button", name=re.compile("Varejo Optico")).click()
        note = viewer.get_by_text("Viewers can read drafts but not change them.")
        expect(note).to_be_visible()
        for name in ("Edit text", "Publish", "Approve", "Decline"):
            expect(viewer.get_by_role("button", name=name, exact=True)).to_be_disabled()
        browser.close()


def _check_written_brief(page: Page) -> None:
    """#352: the brief was written, but its draft does not open: never shown as a failed write."""
    preview = {
        "estimate": {"status": "estimated", "cost_usd": "0.01", "calls": 1},
        "budget": {"monthly_remaining_usd": "9"},
    }
    made = str(uuid.uuid4())

    def write(route: Route) -> None:
        asked = bool((route.request.post_data_json or {}).get("preview"))
        _reply(preview if asked else {"draft": {"id": made}})(route)

    page.route(re.compile(r"/api/v1/briefs/[^/]+/write$"), write)
    page.route(_api(f"drafts/{made}"), _down)
    page.get_by_role("tab", name="Brief").click()
    page.get_by_role("button", name="Write draft").click()
    page.get_by_role("button", name="Write now").click()
    alert = page.get_by_role("alert").filter(has_text="The draft was written but did not open:")
    expect(alert).to_be_visible()
    expect(page.get_by_role("button", name="Write now")).to_have_count(0)
    page.unroute_all()


def test_j_studio_decisions_without_team_collab(studio: tuple[str, dict[str, Any]]) -> None:
    """#352, #353: honest action results, and Gate 2 for the campaign creator only."""
    base, users = studio
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page(locale="en-US", reduced_motion="reduce")
        _sign_in(page, base, users["editor"])
        language = page.get_by_role("combobox", name=re.compile("^(Language|Idioma)$"))
        language.select_option("en-US")
        idea = page.get_by_role("article", name="Desk Idea 3")
        expect(idea).to_be_visible()
        page.route(_api("home"), _down)
        idea.get_by_role("button", name="Skip").click()
        banner = page.get_by_role("alert").filter(has_text=re.compile("^Some of .* did not load"))
        expect(banner).to_be_visible()
        expect(idea).to_have_count(0)
        page.unroute_all()
        banner.get_by_role("button", name="Try again").click()
        expect(banner).to_have_count(0)

        _nav(page, "^Drafts$")
        page.get_by_role("button", name=re.compile("Varejo Optico")).click()
        expect(page.get_by_role("button", name="Approve", exact=True)).to_be_enabled()
        _check_written_brief(page)

        with psycopg.connect(users["db_url"]) as conn:
            workspace_id = uuid.UUID(users["workspace_id"])
            creator = conn.execute(
                "SELECT created_by FROM campaigns WHERE workspace_id = %s LIMIT 1", (workspace_id,)
            ).fetchone()
            assert creator is not None
            services.set_enabled_capabilities(
                conn,
                workspace_id=workspace_id,
                user_id=creator[0],
                enabled_capabilities=[c for c in TEAM_CAPS if c != "team-collab"],
            )
            conn.commit()
        page.reload()
        reason = page.get_by_text(re.compile("^Only the admin who created the campaign approves"))
        expect(reason).to_be_visible()
        for name in ("Approve", "Decline", "Publish"):
            expect(page.get_by_role("button", name=name, exact=True)).to_be_disabled()
        expect(page.get_by_role("button", name="Edit text", exact=True)).to_be_enabled()
        axe = _serious_axe_violations(page, "Draft Studio without team-collab")
        language.select_option("pt-BR")
        expect(
            page.get_by_text(re.compile("^Só o admin que criou a campanha aprova"))
        ).to_be_visible()
        browser.close()
    assert axe == []


def test_j_studio_settings_load_states(studio: tuple[str, dict[str, Any]]) -> None:
    """#289, #290: a panel that did not load shows an alert, and Try again keeps focus."""
    base, users = studio
    brand, apps, campaign = (
        re.compile(rf"/api/v1/{name}(\?|$)") for name in ("brand", "integrations", "campaign")
    )

    def unavailable(route: Route) -> None:
        if route.request.method != "GET":
            route.continue_()
            return
        route.fulfill(status=503, content_type="application/json", body='{"code":"UNAVAILABLE"}')

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        # Reduced motion so axe never scans a view mid-transition.
        page = browser.new_page(locale="en-US", reduced_motion="reduce")
        _sign_in(page, base, users["fresh"])
        language = page.get_by_role("combobox", name=re.compile("^(Language|Idioma)$"))
        alerts = page.get_by_role("alert")

        _check_kept_brand_and_banner(page, base, campaign, unavailable)

        for pattern in (brand, apps):
            page.route(pattern, unavailable)
        page.goto(f"{base}/configuracoes/marca")
        language.select_option("en-US")
        expect(alerts.filter(has_text="The brand voice of ")).to_be_visible()
        expect(alerts.filter(has_text="did not load")).to_have_count(1)
        expect(page.get_by_role("button", name="Save brand")).to_have_count(0)
        found = _serious_axe_violations(page, "Brand panel that did not load")

        retry = page.get_by_role("button", name="Try again")
        retry.focus()
        with page.expect_response(brand):
            page.keyboard.press("Enter")
        expect(retry).not_to_have_attribute("aria-disabled", "true")
        expect(retry).to_be_focused()

        page.unroute(brand, unavailable)
        page.keyboard.press("Enter")
        expect(page.get_by_role("button", name="Save brand")).to_be_visible()
        expect(page.get_by_role("heading", name="Brand Voice", level=3)).to_be_focused()

        # A save that works but cannot be read back must not leave the old form on screen.
        page.route(brand, unavailable)
        page.get_by_role("button", name="Save brand").click()
        expect(alerts.filter(has_text="The brand voice of ")).to_be_visible()
        expect(page.get_by_role("button", name="Save brand")).to_have_count(0)
        expect(alerts.filter(has_text="Your change was saved, but ")).to_be_visible()

        _check_sources_and_refused_save(page, base, brand, unavailable)

        page.goto(f"{base}/configuracoes/marca")
        language.select_option("en-US")
        page.get_by_role("button", name=re.compile("^Connected Apps")).click()
        expect(alerts.filter(has_text="The connected apps of ")).to_be_visible()
        expect(page.get_by_role("button", name="Apply preset")).to_have_count(0)

        page.get_by_role("button", name=re.compile("^Campaign")).click()
        expect(alerts.filter(has_text="The campaign of ")).to_be_visible()
        language.select_option("pt-BR")
        expect(alerts.filter(has_text="A campanha de ")).to_be_visible()

        page.unroute(apps, unavailable)
        page.unroute(campaign, unavailable)
        browser.close()

    assert found == []


def _check_broken_paste(page: Page) -> None:
    """A broken pasted answer is refused under the field and offers no change (#310)."""
    page.get_by_role("button", name="Send to AI").click()
    page.get_by_role("button", name="Preview prompt").click()
    page.get_by_label("Paste the AI's answer").fill("{bad json")
    page.get_by_role("button", name="Show changes").click()
    expect(page.get_by_role("alert").filter(has_text="not valid JSON")).to_be_visible()
    expect(page.get_by_role("button", name="Accept changes")).to_have_count(0)


def _check_bar_clears_header(page: Page) -> None:
    """The sticky decision bar stays below the page header while the draft scrolls (#312)."""
    for width, height in ((375, 667), (768, 600), (1280, 400)):
        page.set_viewport_size({"width": width, "height": height})
        page.goto(page.url)
        expect(page.get_by_role("button", name="Approve", exact=True)).to_be_visible()
        page.evaluate("window.scrollTo(0, 600)")
        page.wait_for_function(
            """() => {
              const header = document.querySelector('header').getBoundingClientRect();
              const bar = document.querySelector('.sticky:not(header)').getBoundingClientRect();
              const side = document.querySelector('aside');
              const clear = !side || side.getBoundingClientRect().left >= bar.right;
              const whole = bar.bottom <= window.innerHeight;
              return window.scrollY > 0 && bar.top >= header.bottom && whole && clear;
            }"""
        )


def _check_late_open(page: Page) -> None:
    """An open that answers after the person left changes nothing."""
    page.reload()
    _nav(page, "^Drafts")
    page.get_by_role("button", name="Back to drafts").click()

    held: list[Route] = []
    page.route(re.compile(r"/api/v1/drafts/[0-9a-f-]+\?"), held.append)
    page.get_by_role("button", name=re.compile("Varejo Optico")).click()
    _nav(page, "^Home$")
    with page.expect_response(re.compile(r"/api/v1/drafts/[0-9a-f-]+\?")):
        held[0].continue_()
    page.wait_for_timeout(200)  # the answer has no visible effect to wait for
    expect(
        page.get_by_role("navigation", name="Main navigation").get_by_role(
            "button", name=re.compile("^Home$")
        )
    ).to_have_attribute("aria-current", "page")
    page.unroute_all()


def _check_busy_then_approved(page: Page) -> None:
    """While Approve runs the actions wait; an approved draft cannot be edited."""
    held: list[Route] = []
    page.route("**/decide", held.append)
    approve = page.get_by_role("button", name="Approve", exact=True)
    approve.click()
    expect(approve).to_be_disabled()
    expect(page.get_by_role("button", name="Decline")).to_be_disabled()
    held[0].continue_()
    expect(page.get_by_role("button", name="Edit text")).to_be_disabled()


def test_j_studio_draft_safety(studio: tuple[str, dict[str, Any]]) -> None:
    """Unsaved text blocks Approve, survives a refused page change, and Discard frees Approve."""
    base, users = studio
    typed = "A title typed but never saved"
    with sync_playwright() as p:
        browser, page = _open_varejo_draft(p, base, users["editor"])
        approve = page.get_by_role("button", name="Approve", exact=True)
        expect(approve).to_be_enabled()
        page.get_by_role("button", name="Edit text").click()
        title = page.get_by_label("Title", exact=True)
        title.fill(typed)
        expect(approve).to_be_disabled()
        hint = page.get_by_role("status").filter(has_text="Save or discard your changes first.")
        expect(hint).to_be_visible()
        axe = _serious_axe_violations(page, "Draft Studio with unsaved text")
        page.once("dialog", lambda dialog: dialog.dismiss())
        _nav(page, "^Home$")
        expect(title).to_have_value(typed)
        page.get_by_role("button", name="Discard changes").click()
        expect(approve).to_be_enabled()
        _check_broken_paste(page)
        _check_bar_clears_header(page)
        _check_late_open(page)
        page.get_by_role("button", name=re.compile("^Drafts")).click()
        page.get_by_role("button", name=re.compile("Varejo Optico")).click()
        _check_busy_then_approved(page)
        browser.close()

    assert axe == []


def test_j_studio_long_lists(studio_origin: tuple[str, str]) -> None:
    """#323, #324: Drafts shows 50 then Show more; Published posts counts only live posts."""
    base, db_url = studio_origin
    with psycopg.connect(db_url) as conn:
        bed = list_bed(conn, "jlists")
        drafts = [list_idea(conn, bed, f"j{n}")[-1] for n in range(53)]
        for mode in ("live", "draft"):
            done = list_idea(conn, bed, mode, ("published",))[-1]
            list_publish(conn, bed, done, mode)
        conn.commit()
    assert len(drafts) == 53
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_context(locale="en-US").new_page()
        _sign_in(page, base, bed["creator_email"])
        page.get_by_role("combobox", name=re.compile("^(Language|Idioma)$")).select_option("en-US")
        _nav(page, "^Drafts")
        cards = page.get_by_role("button", name=re.compile("^Title "))
        expect(cards).to_have_count(50)
        page.get_by_role("button", name="Show more").click()
        expect(cards).to_have_count(55)
        expect(cards.nth(50)).to_be_focused()
        expect(page.get_by_role("button", name="Show more")).to_be_hidden()
        assert _serious_axe_violations(page, "Drafts after Show more") == []
        _nav(page, "^Settings$")
        expect(page.get_by_role("button", name=re.compile("^Published posts"))).to_contain_text(
            re.compile(r"\b1 published post\b")
        )
        browser.close()
