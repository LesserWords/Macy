"""Format slug is validated before any file read or LLM call (issue #169)."""

from __future__ import annotations

import uuid
from collections.abc import Callable
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, patch

import pytest

from engine import config, services
from engine.mcp.server import create_mcp_server
from tests.test_mcp_research_gate1 import _call_mcp_tool

BAD_SLUGS = ["../x", "/etc", "..\\x", "C:\\x", "blog/../blog", "nope-format", ""]
MD = "# Titulo\n\nCorpo do texto de teste."


def _raised(call: Callable[[], Any]) -> Exception | None:
    try:
        call()
    except Exception as exc:  # noqa: BLE001
        return exc
    return None


def _no_side_effects() -> tuple[list[str], Any]:
    """Patch every file read, DB write and LLM path; record any call."""
    hits: list[str] = []

    def _spy(name: str) -> Callable[..., Any]:
        def _fn(*_a: Any, **_k: Any) -> Any:
            hits.append(name)
            return MD

        return _fn

    stack = (
        patch("engine.production.writer.extract_file_to_markdown", _spy("extract")),
        patch("engine.production.rewrite.rewrite_draft", _spy("llm")),
        patch.object(services, "_execute_import_external_draft", _spy("import_db")),
        patch.object(services, "_execute_adapt_draft_for_workspace", _spy("adapt_db")),
        patch.object(services, "_authorize"),
    )

    class _All:
        def __enter__(self) -> None:
            for p in stack:
                p.__enter__()

        def __exit__(self, *exc: object) -> None:
            for p in reversed(stack):
                p.__exit__(*exc)

    return hits, _All()


@pytest.mark.parametrize("slug", BAD_SLUGS)
def test_import_external_draft_refuses_bad_format_slug(slug: str) -> None:
    hits, ctx = _no_side_effects()
    with ctx:
        err = _raised(
            lambda: services.import_external_draft(
                MagicMock(),
                workspace_id=uuid.uuid4(),
                user_id=uuid.uuid4(),
                file_path="draft.md",
                format_slug=slug,
            )
        )
    assert isinstance(err, ValueError)
    assert "format_slug" in str(err)
    assert hits == []


@pytest.mark.parametrize("slug", BAD_SLUGS)
def test_adapt_draft_for_workspace_refuses_bad_format_slug(slug: str) -> None:
    hits, ctx = _no_side_effects()
    with ctx:
        err = _raised(
            lambda: services.adapt_draft_for_workspace(
                MagicMock(),
                workspace_id=uuid.uuid4(),
                user_id=uuid.uuid4(),
                file_path="draft.md",
                format_slug=slug,
            )
        )
    assert isinstance(err, ValueError)
    assert "format_slug" in str(err)
    assert hits == []


@pytest.mark.parametrize("slug", ["blog", "blog-short", "blog-long"])
def test_known_format_slug_still_reaches_import(slug: str) -> None:
    hits, ctx = _no_side_effects()
    with ctx:
        services.import_external_draft(
            MagicMock(),
            workspace_id=uuid.uuid4(),
            user_id=uuid.uuid4(),
            markdown_text=MD,
            format_slug=slug,
        )
    assert hits == ["import_db"]


@pytest.mark.parametrize("tool", ["macy_import_draft", "macy_adapt_draft"])
@pytest.mark.parametrize("slug", BAD_SLUGS)
def test_stateless_mcp_tools_refuse_bad_format_slug(tool: str, slug: str) -> None:
    hits, ctx = _no_side_effects()
    bundle = create_mcp_server(stateless=True, transport="stdio")
    with ctx:
        res = _call_mcp_tool(
            bundle,
            tool,
            {"workspace_id": str(uuid.uuid4()), "body_md": MD, "format_slug": slug},
        )
    assert res.get("ok") is not True
    assert res["error"] == "INVALID_STATE"
    assert "format_slug" in res["message"]
    assert hits == []


@pytest.mark.parametrize("slug", ["../outside", "..\\outside", "/etc", "../../etc"])
def test_load_format_pack_refuses_path_outside_packs_dir(tmp_path: Path, slug: str) -> None:
    (tmp_path / "formats").mkdir()
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "format.yaml").write_text(
        "name: X\nslug: x\nmin_words: 1\nmax_words: 2\nstructure: []\n", encoding="utf-8"
    )
    err = _raised(lambda: config.load_format_pack(slug, base_dir=tmp_path / "formats"))
    assert isinstance(err, config.PackValidationError)


def test_load_format_pack_refuses_symlink_resolving_outside_packs_dir(tmp_path: Path) -> None:
    formats = tmp_path / "formats"
    formats.mkdir()
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "format.yaml").write_text(
        "name: X\nslug: x\nmin_words: 1\nmax_words: 2\nstructure: []\n", encoding="utf-8"
    )
    try:
        (formats / "evil").symlink_to(outside, target_is_directory=True)
    except OSError:
        pytest.skip("symlinks not permitted on this host")
    err = _raised(lambda: config.load_format_pack("evil", base_dir=formats))
    assert isinstance(err, config.PackValidationError)


@pytest.mark.parametrize("slug", ["Blog", "blog_x", "a.b"])
def test_pack_slug_is_lowercase_letters_digits_and_hyphens_only(tmp_path: Path, slug: str) -> None:
    (tmp_path / slug).mkdir()
    err = _raised(lambda: config.load_format_pack(slug, base_dir=tmp_path))
    assert isinstance(err, config.PackValidationError)
    assert err.field == "slug"


def test_unauthorized_caller_gets_permission_error_not_format_error() -> None:
    with patch.object(services, "_execute_require_member", return_value="viewer"):
        err = _raised(
            lambda: services.import_external_draft(
                MagicMock(),
                workspace_id=uuid.uuid4(),
                user_id=uuid.uuid4(),
                markdown_text=MD,
                format_slug="../x",
            )
        )
    assert isinstance(err, PermissionError)


def test_compute_pack_version_ignores_format_slug_outside_packs_dir(tmp_path: Path) -> None:
    packs = tmp_path / "packs"
    (packs / "formats").mkdir(parents=True)
    (packs / "industries").mkdir()
    (packs / "outside").mkdir()
    (packs / "outside" / "secret.txt").write_text("not a pack file", encoding="utf-8")
    kwargs: dict[str, Any] = {"packs_dir": packs, "prompts_dir": tmp_path / "none"}
    assert config.compute_pack_version("x", "../outside", **kwargs) == config.compute_pack_version(
        "x", "missing", **kwargs
    )
