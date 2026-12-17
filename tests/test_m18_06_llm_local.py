"""M18-06 S5: Send to AI `target=local` runs on the optional `llm_local` port (ADR-047)."""

from __future__ import annotations

import json
import socket
import uuid
from decimal import Decimal
from typing import Any

import psycopg
import pytest
from starlette.testclient import TestClient

from engine import cli, db, services
from engine.integrations.config import INHERITABLE_PORTS
from engine.integrations.openai_compat import OllamaLLM
from engine.integrations.registry import PORTS, discover_plugins
from tests.test_llm_cost_and_key_scope import _fake_dns
from tests.test_m18_06_ai_actions import _bed, _login

LAN_URL = "http://192.168.1.20:11434/v1"
PROPOSED_BODY = "# Local\n\nTexto reescrito no servidor local."
FIX: dict[str, Any] = {"kind": "apply_findings", "findings": [{"source": "quality", "index": 0}]}
DNS = {
    "localhost": ["127.0.0.1"],
    "api.openai.com": ["162.159.140.245"],
    "openrouter.ai": ["104.18.2.115"],
    "meta.example": ["169.254.169.254"],
    "mixed.example": ["192.168.1.20", "8.8.8.8"],
    "ollama.lan": ["10.0.0.7"],
}


@pytest.fixture(autouse=True)
def _dns(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(socket, "getaddrinfo", _fake_dns(DNS))


class _Calls:
    """The prompts a patched `OllamaLLM` received, so a test sees whether a call was made."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self.inputs: list[dict[str, Any]] = []

        def complete(_self: OllamaLLM, prompt: str, schema: Any = None, **_kw: Any) -> Any:
            payload = json.loads(prompt.split("\n\nInput:\n", 1)[1])
            self.inputs.append(payload)
            return {**payload["draft"], "body_md": PROPOSED_BODY}

        monkeypatch.setattr(OllamaLLM, "complete", complete)


def _save(  # noqa: PLR0913
    conn: psycopg.Connection[Any],
    bed: dict[str, Any],
    plugin: str,
    settings: dict[str, Any] | None = None,
    *,
    port: str = "llm_local",
    user_id: uuid.UUID | None = None,
) -> dict[str, Any]:
    return services.save_integration(
        conn,
        workspace_id=bed["workspace_id"],
        user_id=user_id or bed["user_id"],
        port=port,
        plugin=plugin,
        settings=settings or {},
    )


def _run_local(
    conn: psycopg.Connection[Any], bed: dict[str, Any], role: str = "editor", **kwargs: Any
) -> dict[str, Any]:
    return services.run_ai_action(
        conn,
        workspace_id=bed["workspace_id"],
        draft_id=bed.get("run_draft_id", bed["draft_id"]),
        user_id=bed[role]["user_id"],
        target="local",
        **{**FIX, **kwargs},
    )


def _ledger(conn: psycopg.Connection[Any], ws_id: uuid.UUID) -> list[tuple[str, Decimal]]:
    with conn.cursor() as cur:
        cur.execute(
            "SELECT vendor, cost_usd FROM usage_ledger WHERE workspace_id = %s ORDER BY id",
            (ws_id,),
        )
        return [(str(v), Decimal(c)) for v, c in cur.fetchall()]


def _lan_bed(conn: psycopg.Connection[Any]) -> dict[str, Any]:
    bed = _bed(conn)
    _save(conn, bed, "ollama", {"base_url": LAN_URL, "free_local": True})
    return bed


def test_registry_lists_llm_local() -> None:
    """The port exists with the two allowed plugins only, and is never inherited."""
    assert "llm_local" in PORTS
    assert set(discover_plugins("llm_local")["llm_local"]) == {"ollama", "openai_compat"}
    assert "llm_local" not in INHERITABLE_PORTS


def test_llm_local_is_not_inheritable(db_conn: psycopg.Connection[Any]) -> None:
    bed = _bed(db_conn)
    parent = _bed(db_conn)
    services.set_workspace_member_role(
        db_conn,
        workspace_id=parent["workspace_id"],
        actor_user_id=parent["user_id"],
        target_user_id=bed["user_id"],
        role="admin",
    )
    with pytest.raises(ValueError, match="cannot be inherited"):
        services.set_integration_parent(
            db_conn,
            workspace_id=bed["workspace_id"],
            user_id=bed["user_id"],
            parent_workspace_id=parent["workspace_id"],
            port="llm_local",
        )


def test_local_target_uses_llm_local(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    """`llm` is openrouter, `llm_local` a LAN ollama with free_local: the local one answers."""
    bed = _lan_bed(db_conn)
    _save(db_conn, bed, "openrouter", port="llm")
    calls = _Calls(monkeypatch)
    before = _ledger(db_conn, bed["workspace_id"])

    out = _run_local(db_conn, bed)

    assert out["target"] == "local"
    assert out["proposal"]["body_md"] == PROPOSED_BODY
    assert Decimal(out["estimate"]["cost_usd"]) == 0
    assert len(calls.inputs) == 1
    assert _ledger(db_conn, bed["workspace_id"]) == [*before, ("custom", Decimal("0"))]


def test_local_run_needs_no_cost_confirmation_and_ignores_the_cap(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Free runs skip the projected cap check, even with the month already at the cap."""
    bed = _lan_bed(db_conn)
    db.record_usage(
        db_conn,
        workspace_id=bed["workspace_id"],
        stage="research",
        kind="llm",
        vendor="openrouter",
        cost_usd=Decimal("100.00")
        - db.get_monthly_spend(db_conn, workspace_id=bed["workspace_id"]),
    )
    db_conn.commit()
    _Calls(monkeypatch)

    assert _run_local(db_conn, bed)["proposal"]["body_md"] == PROPOSED_BODY


@pytest.mark.parametrize("plugin", ["openrouter", "fake", "rss"])
def test_llm_local_plugin_allow_list(db_conn: psycopg.Connection[Any], plugin: str) -> None:
    bed = _bed(db_conn)
    with pytest.raises(ValueError, match="takes only ollama or openai_compat"):
        _save(db_conn, bed, plugin)
    assert (
        db.get_workspace_integration(db_conn, workspace_id=bed["workspace_id"], port="llm_local")
        is None
    )


@pytest.mark.parametrize("plugin", ["ollama", "openai_compat"])
def test_llm_local_accepts_both_plugins_on_a_private_host(
    db_conn: psycopg.Connection[Any], plugin: str
) -> None:
    bed = _bed(db_conn)
    for url in (LAN_URL, "http://localhost:11434/v1", "http://ollama.lan:11434/v1"):
        row = _save(db_conn, bed, plugin, {"base_url": url, "free_local": True})
        assert row["plugin"] == plugin
    assert (
        _save(db_conn, bed, plugin, {"base_url": "http://localhost:11434/v1"})["plugin"] == plugin
    )


@pytest.mark.parametrize("url", [LAN_URL, "http://ollama.lan:11434/v1"])
def test_llm_local_lan_host_needs_free_local(db_conn: psycopg.Connection[Any], url: str) -> None:
    """Without free_local a LAN run would fail as unpriced: refuse at save, naming the setting."""
    bed = _bed(db_conn)
    with pytest.raises(ValueError, match=r"Free on a private \(LAN\) address"):
        _save(db_conn, bed, "ollama", {"base_url": url})


@pytest.mark.parametrize("plugin", ["ollama", "openai_compat"])
def test_llm_local_refuses_a_priced_app(db_conn: psycopg.Connection[Any], plugin: str) -> None:
    """Local runs are recorded at US$ 0, so an app that charges per call is refused."""
    bed = _bed(db_conn)
    with pytest.raises(ValueError, match="must be free"):
        _save(db_conn, bed, plugin, {"base_url": LAN_URL, "unit_cost_usd": "0.01"})
    assert (
        db.get_workspace_integration(db_conn, workspace_id=bed["workspace_id"], port="llm_local")
        is None
    )


def test_priced_local_row_is_refused_when_the_adapter_is_built(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    bed = _bed(db_conn)
    db.upsert_workspace_integration(
        db_conn,
        workspace_id=bed["workspace_id"],
        port="llm_local",
        plugin="ollama",
        settings={"base_url": "http://localhost:11434/v1", "unit_cost_usd": "0.01"},
        secrets=None,
        updated_by=bed["user_id"],
    )
    db_conn.commit()
    calls = _Calls(monkeypatch)
    with pytest.raises(ValueError, match="must be free"):
        _run_local(db_conn, bed)
    assert calls.inputs == []


def test_a_name_that_moves_to_a_public_address_is_refused_at_connect(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    """DNS rebinding: the host passed at build time; the next connect resolves it publicly."""
    from engine import safe_http
    from engine.llm import _resolve_llm_adapter

    bed = _bed(db_conn)
    _save(db_conn, bed, "ollama", {"base_url": "http://ollama.lan:11434/v1", "free_local": True})
    adapter = _resolve_llm_adapter(db_conn, bed["workspace_id"], None, "llm_local")
    assert adapter._checked_addresses() == ("10.0.0.7",)  # type: ignore[attr-defined]
    monkeypatch.setattr(socket, "getaddrinfo", _fake_dns({"ollama.lan": ["8.8.8.8"]}))
    safe_http._lookup_cache.clear()
    with pytest.raises(ValueError, match="Unknown cost"):
        adapter._checked_addresses()  # type: ignore[attr-defined]


@pytest.mark.parametrize(
    ("plugin", "url", "host"),
    [
        ("openai_compat", "https://api.openai.com/v1", "api.openai.com"),
        ("ollama", "https://openrouter.ai/api/v1", "openrouter.ai"),
        ("ollama", "http://8.8.8.8:11434/v1", "8.8.8.8"),
    ],
)
def test_llm_local_refuses_public_host(
    db_conn: psycopg.Connection[Any], plugin: str, url: str, host: str
) -> None:
    bed = _bed(db_conn)
    with pytest.raises(ValueError, match=host.replace(".", r"\.")):
        _save(db_conn, bed, plugin, {"base_url": url})
    assert (
        db.get_workspace_integration(db_conn, workspace_id=bed["workspace_id"], port="llm_local")
        is None
    )


@pytest.mark.parametrize(
    ("url", "message"),
    [
        ("http://meta.example/v1", "must resolve only to loopback or private"),
        ("http://mixed.example:11434/v1", "must resolve only to loopback or private"),
        ("http://nowhere.example:11434/v1", "must resolve only to loopback or private"),
        ("http://[::ffff:8.8.8.8]/v1", "must resolve only to loopback or private"),
        ("http://134744072/v1", "must resolve only to loopback or private"),
        ("http://[fd00:ec2::254]/v1", "forbidden"),
        ("http://169.254.169.254/v1", "forbidden"),
        ("http://[::ffff:169.254.169.254]/v1", "forbidden"),
        ("http://0.0.0.0:11434/v1", "forbidden"),
    ],
)
def test_llm_local_refuses_metadata_and_link_local(
    db_conn: psycopg.Connection[Any], url: str, message: str
) -> None:
    bed = _bed(db_conn)
    with pytest.raises(ValueError, match=message):
        _save(db_conn, bed, "ollama", {"base_url": url})
    assert (
        db.get_workspace_integration(db_conn, workspace_id=bed["workspace_id"], port="llm_local")
        is None
    )


def test_llm_local_rechecked_at_resolve(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    """A row without a base URL falls back to OLLAMA_BASE_URL; a public one fails before a call."""
    bed = _bed(db_conn)
    db.upsert_workspace_integration(
        db_conn,
        workspace_id=bed["workspace_id"],
        port="llm_local",
        plugin="ollama",
        settings={},
        secrets=None,
        updated_by=bed["user_id"],
    )
    db_conn.commit()
    monkeypatch.setenv("OLLAMA_BASE_URL", "https://api.openai.com/v1")
    calls = _Calls(monkeypatch)
    before = _ledger(db_conn, bed["workspace_id"])

    with pytest.raises(ValueError, match=r"api\.openai\.com"):
        _run_local(db_conn, bed)

    assert calls.inputs == []
    assert _ledger(db_conn, bed["workspace_id"]) == before


def test_local_target_without_llm_local_fails(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    """No `llm_local`: no fallback to `llm` or `OpenRouterLLM()`, and no ledger row."""
    import engine.llm as llm_mod

    class _Forbidden:
        def __init__(self, *_a: Any, **_k: Any) -> None:
            raise AssertionError("the local target must not build the paid adapter")

    bed = _bed(db_conn)
    _save(db_conn, bed, "openrouter", port="llm")
    monkeypatch.setattr(llm_mod, "OpenRouterLLM", _Forbidden)
    before = _ledger(db_conn, bed["workspace_id"])

    with pytest.raises(ValueError, match="llm_local"):
        _run_local(db_conn, bed)

    assert _ledger(db_conn, bed["workspace_id"]) == before


def test_local_target_denies_viewer_other_workspace_and_missing_draft(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    bed, other = _lan_bed(db_conn), _bed(db_conn)
    calls = _Calls(monkeypatch)
    with pytest.raises(PermissionError):
        _run_local(db_conn, bed, "viewer")
    with pytest.raises(PermissionError):
        services.run_ai_action(
            db_conn,
            workspace_id=bed["workspace_id"],
            draft_id=bed["draft_id"],
            user_id=other["editor"]["user_id"],
            target="local",
            **FIX,
        )
    with pytest.raises(LookupError):
        _run_local(db_conn, {**bed, "run_draft_id": uuid.uuid4()})
    assert calls.inputs == []


def test_editor_cannot_set_llm_local(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Through the service, the API and the CLI an editor gets PERMISSION_DENIED and no row."""
    from engine.api.app import create_api_app

    bed = _bed(db_conn)
    ws_id, editor = bed["workspace_id"], bed["editor"]
    monkeypatch.setenv("APP_ENV", "development")
    cli_args = [
        "integrations",
        "set",
        "--workspace-id",
        str(ws_id),
        "--port",
        "llm_local",
        "--plugin",
        "ollama",
        "--settings",
        json.dumps({"base_url": LAN_URL, "free_local": True}),
    ]

    with pytest.raises(PermissionError):
        _save(
            db_conn,
            bed,
            "ollama",
            {"base_url": LAN_URL, "free_local": True},
            user_id=editor["user_id"],
        )
    with TestClient(create_api_app()) as client:
        hdrs = _login(client, editor["email"])
        denied = client.put(
            "/api/v1/admin/integrations/llm_local",
            headers=hdrs,
            json={
                "workspace_id": str(ws_id),
                "plugin": "ollama",
                "settings": {"base_url": LAN_URL, "free_local": True},
            },
        )
    cli_editor = cli.main([*cli_args, "--user-id", str(editor["user_id"])])

    assert denied.status_code == 403
    assert denied.json()["code"] == "PERMISSION_DENIED"
    assert cli_editor != 0
    assert db.get_workspace_integration(db_conn, workspace_id=ws_id, port="llm_local") is None

    assert cli.main([*cli_args, "--user-id", str(bed["user_id"])]) == 0
    saved = db.get_workspace_integration(db_conn, workspace_id=ws_id, port="llm_local")
    assert saved is not None
    assert saved["plugin"] == "ollama"


def test_cli_refuses_public_llm_local_host(db_conn: psycopg.Connection[Any]) -> None:
    bed = _bed(db_conn)
    code = cli.main(
        [
            "integrations",
            "set",
            "--workspace-id",
            str(bed["workspace_id"]),
            "--port",
            "llm_local",
            "--plugin",
            "openai_compat",
            "--settings",
            json.dumps({"base_url": "https://api.openai.com/v1"}),
            "--user-id",
            str(bed["user_id"]),
        ]
    )
    assert code != 0
    assert (
        db.get_workspace_integration(db_conn, workspace_id=bed["workspace_id"], port="llm_local")
        is None
    )


def test_routes_run_local_and_report_it_in_the_bundle(
    db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    """The bundle says whether Local AI is set up; the run route accepts `target=local`."""
    from engine.api.app import create_api_app

    bed = _bed(db_conn)
    ws_id, draft_id = str(bed["workspace_id"]), bed["draft_id"]
    monkeypatch.setenv("APP_ENV", "development")
    _Calls(monkeypatch)
    url = f"/api/v1/drafts/{draft_id}/ai-actions"
    body = {"workspace_id": ws_id, **FIX, "target": "local"}

    with TestClient(create_api_app()) as client:
        hdrs = _login(client, bed["editor"]["email"])
        before = client.get(f"/api/v1/drafts/{draft_id}", params={"workspace_id": ws_id}).json()
        unset = client.post(url, headers=hdrs, json=body)
        _save(db_conn, bed, "ollama", {"base_url": LAN_URL, "free_local": True})
        after = client.get(f"/api/v1/drafts/{draft_id}", params={"workspace_id": ws_id}).json()
        ran = client.post(url, headers=hdrs, json=body)

    assert before["has_llm_local"] is False
    assert after["has_llm_local"] is True
    assert unset.status_code == 400
    assert ran.status_code == 200
    assert ran.json()["target"] == "local"
    assert ran.json()["proposal"]["body_md"] == PROPOSED_BODY


def test_local_port_needs_a_workspace() -> None:
    """Without a connection and workspace there is no `llm_local` row to read: no fallback."""
    from engine.contracts import ContentDraft
    from engine.llm import structured_call

    with pytest.raises(ValueError, match="workspace"):
        structured_call(
            stage="write", model_cls=ContentDraft, prompt="p", input="x", port="llm_local"
        )


def _cli_set(bed: dict[str, Any], user_id: Any, port: str, plugin: str, base_url: str) -> int:
    return cli.main(
        [
            "integrations",
            "set",
            "--workspace-id",
            str(bed["workspace_id"]),
            "--port",
            port,
            "--plugin",
            plugin,
            "--settings",
            json.dumps({"base_url": base_url}),
            "--user-id",
            str(user_id),
        ]
    )


def test_cli_editor_cannot_set_any_port(db_conn: psycopg.Connection[Any]) -> None:
    """#209: every CLI port goes through the service, so an editor is refused on `llm` too."""
    bed = _bed(db_conn)
    code = _cli_set(bed, bed["editor"]["user_id"], "llm", "fake", "https://example.com/v1")
    assert code != 0
    assert (
        db.get_workspace_integration(db_conn, workspace_id=bed["workspace_id"], port="llm") is None
    )


@pytest.mark.parametrize("base_url", ["http://169.254.169.254/v1", "http://127.0.0.1:9/v1"])
def test_cli_refuses_metadata_or_loopback_url_on_llm(
    db_conn: psycopg.Connection[Any], base_url: str
) -> None:
    """#209: an admin on the CLI gets the REST URL checks on the `llm` port."""
    bed = _bed(db_conn)
    code = _cli_set(bed, bed["user_id"], "llm", "openai_compat", base_url)
    assert code != 0
    assert (
        db.get_workspace_integration(db_conn, workspace_id=bed["workspace_id"], port="llm") is None
    )
