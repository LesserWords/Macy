"""Front matter of an imported draft: plain values only, and one clear error for the rest."""

from __future__ import annotations

import contextlib
import json
import random
import string
import time
from pathlib import Path
from typing import Any

import psycopg
import pymupdf
import pymupdf4llm  # type: ignore[import-untyped]
import pytest
import yaml

from engine import cli, services
from engine.contracts import ContentDraft, DraftClaim, FAQItem
from engine.mcp.mock_store import DEMO_WS_ID
from engine.mcp.server import create_mcp_server
from engine.production import writer
from tests import test_m16_01_admin_api as admin_api
from tests import test_m18_06_import as import_api
from tests.test_m16_01_admin_api import _client, _login
from tests.test_mcp_research_gate1 import _call_mcp_tool

team = admin_api.team
adapt_ready = import_api.adapt_ready
BODY = "\n---\n\n# Heading\n\nBody text.\n"
ALIAS = "---\nslug: &a stock\ntitle: *a" + BODY
REFUSED = {
    "alias": ALIAS,
    "anchor": "---\ntitle: &t Stock control" + BODY,
    "syntax": "---\ntitle: a: b: c" + BODY,
    "unclosed": "---\ntitle: [a" + BODY,
    "too many lists": "---\nextra: " + "[" * 10 + "]" * 10 + BODY,
    "too many maps": "---\nextra: " + "{a: " * 10 + "b" + "}" * 10 + BODY,
    "bad date": "---\ntitle: 2026-13-45" + BODY,
    "long number": "---\ntitle: " + "9" * 5000 + BODY,
    "long hex number": "---\ntitle: 0x" + "f" * 5000 + BODY,
    "typed date": "---\ndate: !!timestamp soon" + BODY,
    "typed number": "---\ncount: !!int ''" + BODY,
    "typed boolean": "---\nready: !!bool soon" + BODY,
    "boolean title": "---\ntitle: no" + BODY,
    "faq": "---\nfaq: [" + "a, " * 2_000 + "a]" + BODY,
    "claims": "---\nclaims: [{kind: fact, text: a}]" + BODY,
    "claim kind": "---\nclaims: [{kind: private-text, text: a}]" + BODY,
    "list title": "---\ntitle: [a, b]" + BODY,
    "map slug": "---\nslug: {a: b}" + BODY,
    "list description": "---\nmeta_description: [a]" + BODY,
    "binary title": "---\ntitle: !!binary aGVsbG8=" + BODY,
    "long title": f"---\ntitle: {'t' * 301}" + BODY,
    "long slug": f"---\nslug: {'s' * 301}" + BODY,
    "long description": f"---\nmeta_description: {'d' * 501}" + BODY,
    "number of 1,000 characters": f"---\ncount: {'1' * 1000}" + BODY,
    "number with a type": f'---\ncount: !!int "1 :{"1:" * 500}1"' + BODY,
    "tag without a name": "---\ntitle: ! '1:1'" + BODY,
    "tag on a map": "---\ntitle: !!int {=: '1:1'}" + BODY,
    "tag on a list": "---\nextra: !!set [a]" + BODY,
    "201 source addresses": "---\nsource_urls: {"
    + ", ".join(f"d{n}: 'https://example.com/{n}'" for n in range(201))
    + "}"
    + BODY,
    "long front matter": f"---\nnote: {'n' * 100_001}" + BODY,
    "NUL": '---\ntitle: "a\\0b"' + BODY,
    "half a character": '---\ntitle: "\\ud800"' + BODY,
    "same key twice": "---\ntitle: a\ntitle: b" + BODY,
    "same key twice in a list": "---\nfaq: [{question: a, answer: b, answer: c}]" + BODY,
}


@pytest.mark.parametrize("name", REFUSED)
def test_front_matter_that_is_not_plain_is_refused(name: str) -> None:
    error: Exception | None = None
    try:
        writer.parse_markdown_draft(REFUSED[name])
    except Exception as exc:
        error = exc
    assert isinstance(error, ValueError)
    assert str(error).startswith("Front matter ")
    assert len(str(error)) < 200


@pytest.mark.parametrize(
    "name", ["alias", "anchor", "tag on a map", "too many lists", "long front matter"]
)
def test_refused_before_a_value_is_built(monkeypatch: pytest.MonkeyPatch, name: str) -> None:
    calls: list[object] = []

    def _load(*args: object, **_kwargs: object) -> dict[str, Any]:
        calls.append(args)
        return {}

    monkeypatch.setattr(yaml, "load", _load)
    try:
        writer.parse_markdown_draft(REFUSED[name])
        refused = False
    except ValueError:
        refused = True
    assert (refused, calls) == (True, [])


def test_values_at_the_limits_are_kept() -> None:
    head = f"slug: {'s' * 300}\nmeta_description: {'d' * 500}\nnote: "
    # The front matter is the text between the `---` lines, with its two line breaks.
    text = head + "n" * (100_000 - len(head) - 2)
    draft = writer.parse_markdown_draft(f"---\n{text}" + BODY)
    assert (len(draft.slug), len(draft.meta_description)) == (300, 500)


def test_long_heading_gives_a_title_that_can_be_imported_again() -> None:
    draft = writer.parse_markdown_draft(f"# {'t' * 400}\n\nText.")
    assert (len(draft.title), len(draft.slug)) == (300, 300)
    text = services.render_draft_markdown(draft)
    assert writer.parse_markdown_draft(text).title == draft.title


def test_source_urls_are_text_and_limited() -> None:
    def _urls(entries: str) -> dict[str, str]:
        text = f"---\nsource_urls: {{{entries}}}" + BODY
        return services._extract_source_url_map(text)

    address = "https://example.com/a"
    assert _urls(f"d1: '{address}', d2: [a], 3: '{address}', d4: ''") == {"d1": address}
    not_a_map = "---\nsource_urls: text" + BODY
    assert services._extract_source_url_map(not_a_map) == {}
    many = [f"d{n}: '{address}'" for n in range(201)]
    assert len(_urls(", ".join(many[:200]))) == 200
    error = ""
    try:
        _urls(", ".join(many))
    except ValueError as exc:
        error = str(exc)
    assert error == "Front matter field 'source_urls' has more than 200 entries."


def test_long_text_that_is_not_a_number_is_kept() -> None:
    text = f"---\nnote: '{'1' * 1000}'\nline: '{'-' * 1000}'\ntitle: a" + BODY
    assert writer.parse_markdown_draft(text).title == "a"


LONGEST = "# Heading\n\n" + "t" * (200_000 - 11)
TOO_LONG = "The draft is longer than 200000 characters."


@pytest.mark.parametrize("adapt", [False, True])
def test_long_draft_is_refused_by_the_services(
    adapt_ready: dict[str, Any], db_conn: psycopg.Connection[Any], adapt: bool
) -> None:
    ws = str(adapt_ready["workspace_id"])
    db_conn.commit()
    before = _rows(db_conn, ws)
    call = services.adapt_draft_for_workspace if adapt else services.import_external_draft
    error = ""
    try:
        call(
            db_conn,
            workspace_id=adapt_ready["workspace_id"],
            user_id=adapt_ready["admin"],
            markdown_text=LONGEST + "t",
            offline=True,
        )
    except ValueError as exc:
        error = str(exc)
    assert error == TOO_LONG
    assert _rows(db_conn, ws) == before


@pytest.mark.parametrize("mode", ["database", "stateless", "mock"])
@pytest.mark.parametrize("tool", ["macy_import_draft", "macy_adapt_draft"])
def test_long_draft_is_refused_by_mcp(
    adapt_ready: dict[str, Any], db_conn: psycopg.Connection[Any], tool: str, mode: str
) -> None:
    db_conn.commit()
    arguments = {
        "workspace_id": str(adapt_ready["workspace_id"] if mode == "database" else DEMO_WS_ID),
        "body_md": LONGEST + "t",
        "actor_email": adapt_ready["admin_email"] if mode == "database" else "owner@example.com",
        "offline": True,
    }
    server = create_mcp_server(mock=mode == "mock", stateless=mode == "stateless")
    assert TOO_LONG in json.dumps(_call_mcp_tool(server, tool, arguments))


@pytest.mark.parametrize("command", ["import-draft", "adapt-draft"])
def test_long_draft_is_refused_by_the_cli(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], command: str
) -> None:
    file = tmp_path / "draft.md"
    file.write_text(LONGEST + "t", encoding="utf-8")
    assert cli.main([command, "--file", str(file), "--stateless"]) == 1
    assert capsys.readouterr().err.strip() == f"Error: {TOO_LONG}"


def _pdf(file: Path, line: str, *, rows: int = 1, pages: int = 1) -> Path:
    with pymupdf.open() as pdf:  # type: ignore[no-untyped-call]
        for _ in range(pages):
            page = pdf.new_page(width=4000, height=4000)
            for row in range(rows):
                page.insert_text((50, 50 + 20 * row), line)
        pdf.save(file)
    return file


def _count_layout_steps(monkeypatch: pytest.MonkeyPatch) -> list[int]:
    calls: list[int] = []
    real = pymupdf4llm.to_markdown

    def _to_markdown(doc: Any) -> Any:
        calls.append(len(doc))
        return real(doc) if len(doc) == 1 else "# Short"

    monkeypatch.setattr(pymupdf4llm, "to_markdown", _to_markdown)
    return calls


def test_long_pdf_is_refused_before_the_layout_step(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    file = _pdf(tmp_path / "draft.pdf", "word " * 101, rows=100, pages=4)
    calls = _count_layout_steps(monkeypatch)
    assert cli.main(["import-draft", "--file", str(file), "--stateless"]) == 1
    assert capsys.readouterr().err.strip() == f"Error: {TOO_LONG}"
    assert calls == []


@pytest.mark.parametrize("stateless", [True, False])
def test_adapted_pdf_is_read_once(
    adapt_ready: dict[str, Any],
    db_conn: psycopg.Connection[Any],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    stateless: bool,
) -> None:
    file = _pdf(tmp_path / "draft.pdf", "Stock control in a small shop")
    calls = _count_layout_steps(monkeypatch)
    if stateless:
        answer = services.adapt_draft_stateless(file_path=file, offline=True)
    else:
        answer = services.adapt_draft_for_workspace(
            db_conn,
            workspace_id=adapt_ready["workspace_id"],
            user_id=adapt_ready["admin"],
            file_path=file,
            offline=True,
        )
    assert answer["adapted_markdown"].startswith("---\ntitle: ")
    assert calls == [1]


def test_longest_draft_is_accepted() -> None:
    assert len(LONGEST) == 200_000
    assert writer.parse_markdown_draft(LONGEST).title == "Heading"


def test_syntax_error_names_the_line() -> None:
    error = ""
    try:
        writer.parse_markdown_draft("---\nslug: stock\ntitle: a: b" + BODY)
    except Exception as exc:
        error = str(exc)
    assert error == (
        'Front matter is not valid (line 3). Put a value that contains ": " in quotes.'
    )


@pytest.mark.parametrize(
    ("value", "title"),
    [
        ("Stock control", "Stock control"),
        ("'Stock: control'", "Stock: control"),
        ("2026", "2026"),
        ("2026-12-23", "2026-12-23"),
        ("", "Heading"),
        ("t" * 300, "t" * 300),
    ],
)
def test_plain_title_is_kept(value: str, title: str) -> None:
    assert writer.parse_markdown_draft(f"---\ntitle: {value}" + BODY).title == title


def test_hint_about_quotes_is_for_syntax_errors_only() -> None:
    error = ""
    try:
        writer.parse_markdown_draft(REFUSED["bad date"])
    except ValueError as exc:
        error = str(exc)
    assert error == (
        "Front matter is not valid: a date, a number or a character in it is not valid."
    )


NOT_A_MAP = (
    "The text between the first two `---` lines is not `name: value` lines. "
    "Correct it, or remove the lines."
)


@pytest.mark.parametrize(
    "block", ["title:Stock", "title = Stock", "- one\n- two", "# internal note", "A sentence."]
)
def test_text_between_rules_that_is_not_a_map_is_refused(block: str) -> None:
    error = ""
    try:
        writer.parse_markdown_draft(f"---\n{block}\n---\n\nLast part.")
    except ValueError as exc:
        error = str(exc)
    assert error == NOT_A_MAP


OTHER_FORMAT = (
    "The draft starts with JSON or TOML lines. Write them as `name: value` lines between "
    "two `---` lines, or remove them."
)
NO_END = (
    "The first line starts with `---`, but no complete block follows. "
    "Add the closing `---` line, or remove the first line."
)
EMPTY_LINE = (
    "The text between the first two `---` lines has an empty line. "
    "Remove it, add the closing `---` line, "
    "or remove the first line if it is not metadata."
)
NOTE = "title: a\nnote: private"


@pytest.mark.parametrize(
    ("text", "message"),
    [
        (f"---\n{NOTE}\n...\n\nText.", NO_END),
        (f"---\n{NOTE}\n\nText.", NO_END),
        (f"---\n{NOTE}\n  ---\n\nText.", NO_END),
        ("  ---\n  title: a\n  note: private\n  ---\n\nText.", NO_END),
        (f"--- # comment\n{NOTE}\n---\n\nText.", NO_END),
        ("---\n\nText after one rule.", NO_END),
        ('{\n"title": "a"\n}\n\n# Heading\n\nText.', OTHER_FORMAT),
        ('\ufeff+++ \ntitle = "a"\n+++\n\nText.', OTHER_FORMAT),
        ('++++\ntitle = "a"\n++++\n\nText.', OTHER_FORMAT),
        ('{"title": "a", "note": "private"}\n\nText.', OTHER_FORMAT),
        ('{ "title": "a" }\n\nText.', OTHER_FORMAT),
        ("---\ntitle: a\n\n# Heading\n\nTip: buy early\n\n---\n\nMore", EMPTY_LINE),
        ("---\ntitle: a\n \t\nnote: private\n---\n\nText.", EMPTY_LINE),
    ],
)
def test_metadata_without_a_complete_block_is_refused(text: str, message: str) -> None:
    error = ""
    try:
        writer.parse_markdown_draft(text)
    except ValueError as exc:
        error = str(exc)
    assert error == message


@pytest.mark.parametrize(
    "start", ["\n \n\ufeff", "\ufeff\ufeff", "\u200b", "\u2060 \ufeff\n", "\u00ad\u202a", "\x1b "]
)
@pytest.mark.parametrize("line_end", ["\n", "\r"])
def test_hidden_start_and_old_line_ends_do_not_hide_the_metadata(start: str, line_end: str) -> None:
    text = start + f"---\n{NOTE}{BODY}".replace("\n", line_end)
    draft = writer.parse_markdown_draft(text)
    assert (draft.title, draft.body_md) == ("a", "# Heading\n\nBody text.")


def test_empty_front_matter_is_left_out() -> None:
    assert writer.parse_markdown_draft("---\n\n---\n\nText.").body_md == "Text."


@pytest.mark.parametrize("head", ["", "---\r\ntitle: a\r\n---\r\n"])
def test_windows_line_ends_become_plain_line_ends(head: str) -> None:
    draft = writer.parse_markdown_draft(f"{head}# Heading\r\n\r\nText.\r\n")
    assert draft.body_md == "# Heading\n\nText."


@pytest.mark.parametrize(
    "text",
    [
        "# Heading\n\nFirst part.\n\n---\n\na: &a [b]\n\n---\n\nLast part.",
        "{name} has more.",
        "+++ more",
    ],
)
def test_rules_in_the_body_are_not_front_matter(text: str) -> None:
    assert writer.parse_markdown_draft(text).body_md == text


def test_byte_order_mark_before_the_front_matter(tmp_path: Path) -> None:
    file = tmp_path / "draft.md"
    file.write_text("---\ntitle: Controle de estoque na ótica" + BODY, encoding="utf-8-sig")
    draft = writer.parse_markdown_draft(writer.extract_file_to_markdown(file))
    assert draft.title == "Controle de estoque na ótica"
    assert draft.body_md == "# Heading\n\nBody text."


def _rows(conn: psycopg.Connection[Any], workspace_id: str) -> tuple[Any, ...] | None:
    return conn.execute(
        """
        SELECT (SELECT count(*) FROM runs WHERE workspace_id = %(ws)s),
               (SELECT count(*) FROM documents WHERE workspace_id = %(ws)s),
               (SELECT count(*) FROM drafts WHERE workspace_id = %(ws)s)
        """,
        {"ws": workspace_id},
    ).fetchone()


@pytest.mark.parametrize("adapt", [False, True])
@pytest.mark.parametrize(
    "name",
    [
        "alias",
        "syntax",
        "too many lists",
        "typed date",
        "201 source addresses",
        "NUL",
        "half a character",
        "claim kind",
    ],
)
def test_import_route_answers_400(
    adapt_ready: dict[str, Any],
    db_conn: psycopg.Connection[Any],
    monkeypatch: pytest.MonkeyPatch,
    name: str,
    adapt: bool,
) -> None:
    ws = str(adapt_ready["workspace_id"])
    db_conn.commit()
    before = _rows(db_conn, ws)
    body = {"workspace_id": ws, "body_md": REFUSED[name], "adapt": adapt}
    with _client(monkeypatch) as client:
        monkeypatch.setattr(client._transport, "raise_server_exceptions", False)
        hdrs = _login(client, adapt_ready["editor_email"])
        answer = client.post("/api/v1/drafts/import", json=body, headers=hdrs)
    assert answer.status_code == 400
    assert answer.json()["code"] == "INVALID_REQUEST"
    assert answer.json()["user_message"].startswith("Front matter ")
    db_conn.commit()
    assert _rows(db_conn, ws) == before


@pytest.mark.parametrize("adapt", [False, True])
@pytest.mark.parametrize(
    "case",
    [
        (LONGEST + "t", TOO_LONG),
        ("# Heading\n\na\0b", "The draft has a character that Macy cannot save."),
        ("---\n# Heading, an internal note\n---\n\nText.", NOT_A_MAP),
    ],
)
def test_import_route_checks_the_role_and_then_the_text(
    adapt_ready: dict[str, Any],
    db_conn: psycopg.Connection[Any],
    monkeypatch: pytest.MonkeyPatch,
    case: tuple[str, str],
    adapt: bool,
) -> None:
    text, message = case
    ws = str(adapt_ready["workspace_id"])
    db_conn.commit()
    before = _rows(db_conn, ws)
    body = {"workspace_id": ws, "body_md": text, "adapt": adapt}
    answers = []
    with _client(monkeypatch) as client:
        monkeypatch.setattr(client._transport, "raise_server_exceptions", False)
        for who in ("viewer", "editor"):
            hdrs = _login(client, adapt_ready[f"{who}_email"])
            answers.append(client.post("/api/v1/drafts/import", json=body, headers=hdrs))
    assert [answer.status_code for answer in answers] == [403, 400]
    assert answers[1].json()["user_message"] == message
    assert all("Heading" not in answer.text for answer in answers)
    db_conn.commit()
    assert _rows(db_conn, ws) == before


def test_claim_kind_error_names_the_field_and_the_kinds() -> None:
    error = ""
    try:
        writer.parse_markdown_draft(REFUSED["claim kind"])
    except ValueError as exc:
        error = str(exc)
    assert error == (
        "Front matter field 'claims.0.kind': Input should be 'fact', 'analysis' or 'recommendation'"
    )


@pytest.mark.parametrize(
    ("kind", "stored"),
    [("''", "analysis"), ("' Analysis '", "analysis"), ("RECOMMENDATION", "recommendation")],
)
def test_claim_kind_that_the_database_holds_is_kept(kind: str, stored: str) -> None:
    text = f"---\nclaims: [{{kind: {kind}, text: a}}]" + BODY
    kinds: list[str] = []
    with contextlib.suppress(ValueError):
        kinds = [claim.kind for claim in writer.parse_markdown_draft(text).claims]
    assert kinds == [stored]


@pytest.mark.parametrize("size", [2_500, 2_501])
def test_long_source_address_is_refused_before_a_write(
    adapt_ready: dict[str, Any],
    db_conn: psycopg.Connection[Any],
    monkeypatch: pytest.MonkeyPatch,
    size: int,
) -> None:
    monkeypatch.setattr("engine.safe_http.resolve_and_validate_host", lambda _host: ["203.0.113.1"])
    ws = str(adapt_ready["workspace_id"])
    db_conn.commit()
    before = _rows(db_conn, ws)
    # The database index can compress a repeated text, so this one is random.
    path = "".join(random.Random(1).choices(string.ascii_letters, k=size))  # noqa: S311
    address = f"https://example.com/{path}"[:size]
    body = {
        "workspace_id": ws,
        "body_md": f"---\nsource_urls: {{d1: '{address}'}}" + BODY,
        "adapt": True,
    }
    with _client(monkeypatch) as client:
        monkeypatch.setattr(client._transport, "raise_server_exceptions", False)
        hdrs = _login(client, adapt_ready["editor_email"])
        answer = client.post("/api/v1/drafts/import", json=body, headers=hdrs)
    db_conn.commit()
    if size == 2_500:
        assert answer.status_code == 201
        return
    assert answer.status_code == 400
    assert answer.json()["user_message"] == "Source address 1 is longer than 2500 bytes."
    assert _rows(db_conn, ws) == before


def test_nine_levels_are_accepted() -> None:
    draft = writer.parse_markdown_draft("---\nextra: " + "[" * 9 + "]" * 9 + "\ntitle: a" + BODY)
    assert draft.title == "a"


def test_mcp_import_refuses_it() -> None:
    arguments = {
        "workspace_id": str(DEMO_WS_ID),
        "body_md": ALIAS,
        "actor_email": "owner@example.com",
    }
    server = create_mcp_server(mock=True, transport="stdio")
    answer = _call_mcp_tool(server, "macy_import_draft", arguments)
    assert "Front matter cannot use YAML anchors" in json.dumps(answer)


def test_exported_draft_is_imported_again_with_a_byte_order_mark() -> None:
    draft = ContentDraft(
        title="Estoque: guia",
        slug="estoque-guia",
        meta_description="Como reduzir perdas",
        body_md="# Estoque\n\nTexto.",
        faq=[FAQItem(question="Quando?", answer="Todo mês.")],
        claims=[DraftClaim(text=f"Dado {n}: " + "x" * 250, kind="analysis") for n in range(170)],
    )
    text = "\ufeff" + services.render_draft_markdown(
        draft, source_url_by_doc_id={"d1": "https://example.com/a"}
    )
    back = writer.parse_markdown_draft(text)
    assert back.model_dump(exclude={"image_slots"}) == draft.model_dump(exclude={"image_slots"})
    adapted = services.adapt_draft_stateless(markdown_text=text, offline=True)
    assert "https://example.com/a" in adapted["adapted_markdown"]


@pytest.mark.parametrize("value", ["a\n\nb", "a: b\n\n\n- c\n\n---\n\nd: 'e'", 'a\n\n# b "c"'])
def test_export_with_empty_lines_in_its_values_is_imported_again(value: str) -> None:
    draft = ContentDraft(
        title=value,
        slug="stock",
        meta_description=value,
        body_md="# Stock\n\nText.",
        faq=[FAQItem(question=value, answer=f"{value}\n")],
        claims=[DraftClaim(text=value, kind="analysis")],
    )
    back = writer.parse_markdown_draft(services.render_draft_markdown(draft))
    assert back.model_dump(exclude={"image_slots"}) == draft.model_dump(exclude={"image_slots"})


# Accents that are not in order: Unicode sorts them in a time that grows with the square.
ACCENTS = "\u0301\u0323" * 99_000


def test_stateless_check_of_many_accents_ends_in_time() -> None:
    start = time.perf_counter()
    services.check_draft_stateless(markdown_text=f"# Stock\n\nText a{ACCENTS}")
    assert time.perf_counter() - start < 5


def test_claim_check_of_many_accents_ends_in_time() -> None:
    arguments = {
        "workspace_id": str(DEMO_WS_ID),
        "claims": ["Shops sold more glasses.", "The market grew."],
        "passages": [f"Shops sold more glasses. a{ACCENTS}"],
        "actor_email": "owner@example.com",
    }
    server = create_mcp_server(mock=True, transport="stdio")
    start = time.perf_counter()
    answer = _call_mcp_tool(server, "macy_verify_claims", arguments)
    assert time.perf_counter() - start < 5
    assert "supported" in json.dumps(answer)


def test_cli_import_and_stateless_check_refuse_it(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    file = tmp_path / "draft.md"
    file.write_text(ALIAS, encoding="utf-8")
    assert cli.main(["import-draft", "--file", str(file), "--stateless"]) == 1
    assert capsys.readouterr().err.startswith("Error: Front matter ")
    error = ""
    try:
        result = services.check_draft_stateless(markdown_text=ALIAS)
        error = json.dumps(result, default=str)
    except ValueError as exc:
        error = str(exc)
    assert error.startswith("Front matter ")
