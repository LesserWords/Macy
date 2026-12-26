"""Offline Playwright E2E journey J-POCKET (Studio Onboarding Wizard + Path B stateless smoke)."""

from __future__ import annotations

import contextlib
import json
import os
import re
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path

from playwright.sync_api import Page, Playwright, expect, sync_playwright

from tests.e2e.editorial_helpers import ROOT_DIR, create_isolated_modes_db, studio_server


def _step_through_wizard(page: Page, *, llm_base_url: str = "", free_local: bool = False) -> None:
    expect(page.get_by_text("Step 1 of 3")).to_be_visible()
    page.get_by_label("Email").fill("jpocket@example.com")
    page.get_by_label("Password").fill("pocket-e2e-pass-123")
    page.get_by_label("Workspace name").fill("Pocket E2E")
    page.get_by_role("button", name="Next").click()

    expect(page.get_by_text("Step 2 of 3")).to_be_visible()
    expect(page.get_by_role("checkbox", name="Content Compliance & JSON-LD")).to_be_disabled()
    editorial = page.get_by_role("checkbox", name="Editorial Pipeline")
    if editorial.is_checked():
        editorial.uncheck()  # solo audit-only setup
    if llm_base_url:
        page.get_by_label("Quick setup").select_option("local_ollama")
        page.get_by_label("Local AI address").fill(llm_base_url)
        if free_local:
            page.get_by_role("checkbox", name=re.compile("Free on a private")).check()
    else:
        page.get_by_label("Quick setup").select_option("pocket_free")
    page.get_by_role("button", name="Next").click()

    expect(page.get_by_text("Step 3 of 3")).to_be_visible()
    page.get_by_role("button", name="Finish setup").click()


def test_j_pocket_setup_wizard_and_path_b_stateless_smoke(tmp_path: Path) -> None:
    """J-POCKET: an empty Pocket database opens the Studio wizard; Path B works with no DB."""
    data_dir = tmp_path / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    page_errors: list[str] = []
    with (
        create_isolated_modes_db() as db_url,
        studio_server(
            {"POCKET_MODE": "true", "DATABASE_URL": db_url, "MACY_DATA_DIR": str(data_dir)}
        ) as base_url,
        sync_playwright() as p,
    ):
        browser = p.chromium.launch(headless=True)
        page = browser.new_page(locale="en-US")
        page.on("pageerror", lambda err: page_errors.append(str(err)))
        page.goto(f"{base_url}/", wait_until="networkidle")

        _step_through_wizard(page)

        nav = page.get_by_role("navigation")
        # #271: setup hashes the password (PBKDF2), which takes seconds on a loaded machine.
        expect(nav).to_be_visible(timeout=30_000)
        expect(page.get_by_text("Pocket E2E").first).to_be_visible()
        expect(nav).to_contain_text("SEO")
        expect(nav).not_to_contain_text(re.compile("Ideas|Runs"))

        # Offline audit: a private address gets a plain-language error, no stack trace.
        nav.get_by_role("button", name=re.compile("SEO")).click()
        page.get_by_label(re.compile("Page address")).fill("http://127.0.0.1/")
        page.get_by_role("button", name=re.compile("Check page")).click()
        alert = page.get_by_role("alert")
        expect(alert).to_be_visible()
        expect(alert).not_to_contain_text("Traceback")
        browser.close()

    assert page_errors == []
    assert (data_dir / ".macy_secrets.json").is_file()

    # Path B smoke check with DATABASE_URL removed completely
    import tempfile

    stateless_env = {k: v for k, v in os.environ.items() if k != "DATABASE_URL"}
    with tempfile.TemporaryDirectory(prefix="macy_pb_") as pb_dir:
        draft_md = Path(pb_dir) / "sample.md"
        draft_md.write_text(
            "# Lentes Multifocais\n\nConteudo educativo com boas praticas de visao preventiva.",
            encoding="utf-8",
        )
        cli_res = subprocess.run(  # noqa: S603
            [
                sys.executable,
                "-m",
                "engine.cli",
                "import-draft",
                "--file",
                str(draft_md),
                "--stateless",
                "--json",
            ],
            cwd=str(ROOT_DIR),
            env=stateless_env,
            capture_output=True,
            text=True,
            check=True,
        )
    payload = json.loads(cli_res.stdout)
    assert payload["stateless"] is True
    assert payload["verdict"] in {"PASS", "REVISION", "REJECT"}

    mcp_res = subprocess.run(  # noqa: S603
        [
            sys.executable,
            "-m",
            "engine.cli",
            "mcp",
            "--transport",
            "stdio",
            "--stateless",
            "--check",
        ],
        cwd=str(ROOT_DIR),
        env=stateless_env,
        capture_output=True,
        text=True,
        check=True,
    )
    assert "mode=stateless" in mcp_res.stderr or "mode=stateless" in mcp_res.stdout


def _save_app(page: Page) -> None:
    """#201: wait until the save lands, so **Test** never runs on the old config."""
    with page.expect_response(
        lambda r: r.request.method == "PUT" and r.url.endswith("/api/v1/admin/integrations/llm")
    ) as saved:
        page.get_by_role("button", name="Save app").click()
    assert saved.value.ok


@contextlib.contextmanager
def _pocket_studio(tmp_path: Path) -> Iterator[tuple[str, Playwright]]:
    data_dir = tmp_path / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    env = {"POCKET_MODE": "true", "MACY_DATA_DIR": str(data_dir)}
    with (
        create_isolated_modes_db() as db_url,
        studio_server({**env, "DATABASE_URL": db_url}) as base_url,
        sync_playwright() as p,
    ):
        yield base_url, p


def test_j_pocket_private_llm_host_needs_free_local(tmp_path: Path) -> None:
    """#151: an unpriced LAN LLM host fails **Test** until an admin ticks free_local."""
    with _pocket_studio(tmp_path) as (base_url, p):
        browser = p.chromium.launch(headless=True)
        page = browser.new_page(locale="en-US")
        page.goto(f"{base_url}/", wait_until="networkidle")
        _step_through_wizard(page)
        expect(page.get_by_role("navigation")).to_be_visible(timeout=30_000)

        page.goto(f"{base_url}/configuracoes/apps", wait_until="networkidle")
        page.get_by_label("Service type").select_option("llm")
        page.locator("select:has(option:text-is('ollama'))").select_option("ollama")
        page.locator("label", has_text="Service address (URL)").locator("input").fill(
            "http://10.255.0.1:11434/v1"
        )
        _save_app(page)

        row = (
            page.get_by_role("list", name="Connected apps")
            .get_by_role("listitem")
            .filter(has_text="ollama")
        )
        row.get_by_role("button", name="Test AI writing model").click()
        expect(row).to_contain_text("Could not connect")

        page.locator("label", has_text="Free on a private").locator("input").check()
        _save_app(page)
        row.get_by_role("button", name="Test AI writing model").click()
        expect(row).to_contain_text("Connected")
        browser.close()


def test_j_pocket_wizard_free_local_makes_docker_host_test_ok(tmp_path: Path) -> None:
    """#170: Docker-style address + wizard checkbox -> Connected apps **Test** is OK."""
    with _pocket_studio(tmp_path) as (base_url, p):
        browser = p.chromium.launch(headless=True)
        page = browser.new_page(locale="en-US")
        page.goto(f"{base_url}/", wait_until="networkidle")
        _step_through_wizard(page, llm_base_url="http://10.255.0.1:11434/v1", free_local=True)
        expect(page.get_by_role("navigation")).to_be_visible(timeout=30_000)

        page.goto(f"{base_url}/configuracoes/apps", wait_until="networkidle")
        row = (
            page.get_by_role("list", name="Connected apps")
            .get_by_role("listitem")
            .filter(has_text="ollama")
        )
        row.get_by_role("button", name="Test AI writing model").click()
        expect(row).to_contain_text("Connected")
        browser.close()
