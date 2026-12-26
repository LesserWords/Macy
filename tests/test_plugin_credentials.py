"""Plugin credentials are stored encrypted and no answer, event or webhook shows them."""

from __future__ import annotations

import importlib
import json
import pkgutil
import re
import traceback
import uuid
from collections.abc import Callable
from pathlib import Path
from typing import Annotated, Any, Literal

import psycopg
import pytest
from cryptography.fernet import Fernet
from psycopg.types.json import Jsonb
from pydantic import AfterValidator, Field, SecretStr, create_model
from pydantic_core import PydanticCustomError

from engine import cli, db, integrations, pipeline, services
from engine.integrations.config import decrypt_secrets, encrypt_secrets, set_workspace_integration
from engine.integrations.gsc import GSCAnalyticsSource
from engine.integrations.openai_compat import UniversalOpenAILLM
from engine.integrations.openrouter import OpenRouterLLM
from engine.safe_http import SafeResponse, UnsafeURLError
from tests import test_m16_01_admin_api as admin_api
from tests import test_m18_05_integration_inheritance as inheritance
from tests.test_m16_01_admin_api import _client, _login
from tests.test_pipeline import _make_pipeline_run, _setup_test_workspace_and_campaign
from tests.test_publishing import _seed_pass_draft_bed

team = admin_api.team
APPS = "/api/v1/admin/integrations/analytics_source"
CREDENTIALS = {
    "client_secret": "VALUE-one",
    "refresh_token": "VALUE-two",
    "service_account_json": '{"private_key": "VALUE-three"}',
}
SHOWN = {"site_url": "https://example.com/", "auth_mode": "oauth2", "client_id": "client-1"}


@pytest.fixture
def key(monkeypatch: pytest.MonkeyPatch) -> str:
    value = Fernet.generate_key().decode()
    monkeypatch.setenv("APP_ENCRYPTION_KEY", value)
    monkeypatch.setattr("engine.safe_http.resolve_and_validate_host", lambda host: None)
    return value


@pytest.fixture
def cli_key(db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch, key: str) -> str:
    """The command opens its own connection; other tests' apps must not be in its list."""
    monkeypatch.setenv("DATABASE_URL", db_conn.info.dsn + f" password={db_conn.info.password}")
    db_conn.execute("DELETE FROM workspace_integrations")
    return key


def _command(args: list[str]) -> int:
    try:
        return cli.main(args)
    except SystemExit as exc:  # argparse refused the arguments
        return int(exc.code or 0)


def _stored(conn: psycopg.Connection[Any], ws: uuid.UUID) -> dict[str, Any]:
    row = db.get_workspace_integration(conn, workspace_id=ws, port="analytics_source")
    assert row is not None
    return row


def _put(
    conn: psycopg.Connection[Any],
    who: dict[str, Any],
    settings: dict[str, Any],
    secrets: bytes | None = None,
) -> None:
    """Store a row as given, without the split that a save does."""
    db.upsert_workspace_integration(
        conn,
        workspace_id=who["workspace_id"],
        port="analytics_source",
        plugin="gsc",
        settings=settings,
        secrets=secrets,
        updated_by=who["admin"],
    )


@pytest.mark.parametrize("given_as", ["secrets", "settings"])
def test_saved_credentials_are_encrypted_and_never_shown(
    team: dict[str, Any],
    db_conn: psycopg.Connection[Any],
    monkeypatch: pytest.MonkeyPatch,
    key: str,
    given_as: str,
) -> None:
    ws = team["workspace_id"]
    services.save_subscription(
        workspace_id=ws,
        user_id=team["admin"],
        url="https://receiver.example.com/in",
        event_types=["settings.changed"],
    )
    body: dict[str, Any] = {"settings": dict(SHOWN), "secrets": {}}
    body[given_as] |= CREDENTIALS
    with _client(monkeypatch) as client:
        hdrs = _login(client, team["admin_email"])
        saved = client.put(
            APPS, json={"workspace_id": str(ws), "plugin": "gsc", **body}, headers=hdrs
        )
        assert saved.status_code == 200, saved.text
        _login(client, team["viewer_email"])
        listed = client.get(f"/api/v1/integrations?workspace_id={ws}")
    row = _stored(db_conn, ws)
    assert "VALUE" not in json.dumps(row["settings"])
    assert decrypt_secrets(row["secrets"], key) == CREDENTIALS
    assert "VALUE" not in saved.text + listed.text
    [app] = [i for i in listed.json()["items"] if i["port"] == "analytics_source"]
    assert app["secret_set"] == dict.fromkeys(CREDENTIALS, True)

    sent: list[str] = []

    def _receive(method: str, url: str, **kwargs: Any) -> SafeResponse:
        sent.append(str(kwargs["data"]))
        return SafeResponse(status_code=200, headers={}, content=b"")

    monkeypatch.setattr("engine.safe_http.safe_request", _receive)
    services.deliver_webhooks(workspace_id=ws, batch_size=50)
    events = db.list_events(db_conn, workspace_id=ws, event_type="settings.changed")
    assert "client-1" in "".join(sent)
    assert "VALUE" not in "".join(sent)
    assert "VALUE" not in json.dumps([e["payload"] for e in events])


def test_credential_in_a_stored_setting_is_not_shown_and_is_kept_on_save(
    team: dict[str, Any], db_conn: psycopg.Connection[Any], key: str
) -> None:
    ws = team["workspace_id"]
    _put(db_conn, team, {**SHOWN, **CREDENTIALS})
    [app] = services.list_integrations(db_conn, workspace_id=ws, user_id=team["viewer"])
    assert "VALUE" not in json.dumps(app["settings"])
    assert app["masked_secrets"] == dict.fromkeys(CREDENTIALS, "********")
    services.save_integration(
        db_conn,
        workspace_id=ws,
        user_id=team["admin"],
        port="analytics_source",
        plugin="gsc",
        settings={**SHOWN, "client_id": "client-2"},
        secrets={"refresh_token": "VALUE-new"},
    )
    row = _stored(db_conn, ws)
    assert "VALUE" not in json.dumps(row["settings"])
    assert decrypt_secrets(row["secrets"], key) == {**CREDENTIALS, "refresh_token": "VALUE-new"}
    events = db.list_events(db_conn, workspace_id=ws, event_type="settings.changed")
    assert "VALUE" not in json.dumps([e["payload"] for e in events])


def test_encrypted_value_wins_over_a_setting_on_save(
    team: dict[str, Any], db_conn: psycopg.Connection[Any], key: str
) -> None:
    stored = encrypt_secrets({"refresh_token": "VALUE-newer"}, key)
    _put(db_conn, team, {**SHOWN, **CREDENTIALS}, stored)
    services.save_integration(
        db_conn,
        workspace_id=team["workspace_id"],
        user_id=team["admin"],
        port="analytics_source",
        plugin="gsc",
        settings={**SHOWN, "client_secret": "VALUE-sent"},
        secrets={"client_secret": "VALUE-sent-as-secret"},
    )
    row = _stored(db_conn, team["workspace_id"])
    assert "VALUE" not in json.dumps(row["settings"])
    assert decrypt_secrets(row["secrets"], key) == {
        **CREDENTIALS,
        "refresh_token": "VALUE-newer",
        "client_secret": "VALUE-sent-as-secret",
    }


@pytest.mark.parametrize("plugin", ["gsc", "removed-plugin"])
def test_another_plugin_takes_over_no_credential(
    team: dict[str, Any], db_conn: psycopg.Connection[Any], key: str, plugin: str
) -> None:
    ws = team["workspace_id"]
    _put(db_conn, team, {**SHOWN, **CREDENTIALS})
    db_conn.execute(
        "UPDATE workspace_integrations SET plugin = %s WHERE workspace_id = %s", (plugin, ws)
    )
    [app] = services.list_integrations(db_conn, workspace_id=ws, user_id=team["viewer"])
    assert "VALUE" not in json.dumps(app["settings"])
    services.save_integration(
        db_conn,
        workspace_id=ws,
        user_id=team["admin"],
        port="analytics_source",
        plugin="fake",
        settings={},
        secrets={},
    )
    row = _stored(db_conn, ws)
    assert "VALUE" not in json.dumps(row["settings"])
    assert row["secrets"] is None
    events = db.list_events(db_conn, workspace_id=ws, event_type="settings.changed")
    assert "VALUE" not in json.dumps([e["payload"] for e in events])


@pytest.mark.parametrize(
    ("sent", "field"),
    [
        ({"service_account_json": {"private_key": "VALUE-three"}}, "service_account_json"),
        ({"refreshtoken": "VALUE-two"}, "refreshtoken"),
    ],
)
def test_refused_settings_are_named_without_their_values(
    team: dict[str, Any],
    db_conn: psycopg.Connection[Any],
    key: str,
    sent: dict[str, Any],
    field: str,
) -> None:
    with pytest.raises(ValueError, match=field) as refused:
        services.save_integration(
            db_conn,
            workspace_id=team["workspace_id"],
            user_id=team["admin"],
            port="analytics_source",
            plugin="gsc",
            settings={**SHOWN, **sent},
            secrets={},
        )
    assert "VALUE" not in str(refused.value)


USER_PART = "remove the user name and password from the address, and write another '@' as '%40'"
HIDDEN = "enter the full address again, because 'hidden address' only stands for one"
BAD_PORT = "the port must be a number from 0 to 65535"


@pytest.mark.parametrize(
    ("port", "plugin", "field", "address", "advice"),
    [
        ("llm", "openai_compat", "base_url", "http://user:VALUE@127.0.0.1:8000/v1", USER_PART),
        ("llm", "ollama", "base_url", "http://VALUE@127.0.0.1:11434/v1", USER_PART),
        ("llm", "openai_compat", "base_url", "http://user:12345/VALUE@127.0.0.1/v1", USER_PART),
        (
            "publisher",
            "http_webhook",
            "endpoint_url",
            "https://u:12345/VALUE@h.example.com",
            USER_PART,
        ),
        ("llm", "openai_compat", "base_url", "http://admin:/VALUE@127.0.0.1/v1", USER_PART),
        ("llm", "openai_compat", "base_url", "http://admin:?VALUE@127.0.0.1/v1", USER_PART),
        ("publisher", "http_webhook", "endpoint_url", "https://u:#VALUE@h.example.com", USER_PART),
        ("publisher", "http_webhook", "endpoint_url", "hidden address", HIDDEN),
        ("publisher", "http_webhook", "endpoint_url", "https://u:VALUE@example.com", USER_PART),
        ("publisher", "http_webhook", "endpoint_url", "https://example.com:VALUE/in", BAD_PORT),
        ("llm", "openai_compat", "base_url", "http://user:VALUE/key@127.0.0.1/v1", BAD_PORT),
    ],
)
def test_address_with_a_user_part_or_a_bad_port_is_refused(  # noqa: PLR0913
    team: dict[str, Any],
    db_conn: psycopg.Connection[Any],
    key: str,
    port: str,
    plugin: str,
    field: str,
    address: str,
    advice: str,
) -> None:
    ws = team["workspace_id"]
    text = ""
    try:
        services.save_integration(
            db_conn,
            workspace_id=ws,
            user_id=team["admin"],
            port=port,
            plugin=plugin,
            settings={field: address},
        )
    except ValueError as exc:
        text = str(exc)
    assert text == f"Unsafe URL in setting '{field}': {advice}"
    assert db.get_workspace_integration(db_conn, workspace_id=ws, port=port) is None


@pytest.mark.parametrize(
    ("field", "value", "advice"),
    [
        ("proxy", "socks5://user:VALUE@proxy.example.com", USER_PART),
        ("proxy", "socks5://admin:/VALUE@proxy.example.com", USER_PART),
        ("mirrors", ["https://a.example.com", "https://user:VALUE@b.example.com"], USER_PART),
        ("routes", {"main": "https://user:VALUE@c.example.com"}, USER_PART),
        ("proxy", "hidden address", HIDDEN),
        ("mirrors", ["https://a.example.com", "hidden address"], HIDDEN),
        ("routes", {"main": "hidden address"}, HIDDEN),
    ],
)
def test_user_part_under_any_name_is_refused(  # noqa: PLR0913
    team: dict[str, Any],
    db_conn: psycopg.Connection[Any],
    monkeypatch: pytest.MonkeyPatch,
    field: str,
    value: Any,
    advice: str,
) -> None:
    fields: dict[str, Any] = {field: (type(value), type(value)())}
    outside = type("Outside", (), {"Settings": create_model("Settings", **fields)})
    monkeypatch.setattr(services, "get_plugin", lambda port, plugin: outside)
    with pytest.raises(ValueError, match=f"^Unsafe URL in setting '{field}': {advice}$"):
        services.save_integration(
            db_conn,
            workspace_id=team["workspace_id"],
            user_id=team["admin"],
            port="publisher",
            plugin="outside",
            settings={field: value},
        )


@pytest.mark.parametrize(
    ("stored", "shown"),
    [
        ("http://user:VALUE@127.0.0.1:8000/v1", "http://127.0.0.1:8000/v1"),
        ("http://user:VALUE/key@127.0.0.1/v1", "hidden address"),
        ("http://user:12345/VALUE@127.0.0.1/v1", "hidden address"),
        ("http://admin:/VALUE@10.0.0.5/v1", "hidden address"),
        ("http://admin:?VALUE@10.0.0.5/v1", "hidden address"),
        ("http://admin:#VALUE@10.0.0.5/v1", "hidden address"),
        ("http://admin:/VALUE/@10.0.0.5/v1", "hidden address"),
        ("http://admin:12345/@10.0.0.5/v1", "hidden address"),
        ("http://us@er:/VALUE/@10.0.0.5/v1", "hidden address"),
        ("http://127.0.0.1:8000/v1?a=b#c", "http://127.0.0.1:8000/v1?a=b#c"),
        ("http://[::1]/@x?mail=a@b", "http://[::1]/@x?mail=a@b"),
        ("https://medium.com/@w", "https://medium.com/@w"),
    ],
)
def test_viewer_sees_no_user_part_of_a_stored_address(  # noqa: PLR0913
    team: dict[str, Any],
    db_conn: psycopg.Connection[Any],
    monkeypatch: pytest.MonkeyPatch,
    key: str,
    stored: str,
    shown: str,
) -> None:
    ws = team["workspace_id"]
    db.upsert_workspace_integration(
        db_conn,
        workspace_id=ws,
        port="llm",
        plugin="openai_compat",
        settings={"base_url": stored, "models_by_stage": {"brief": "m"}},
        secrets=encrypt_secrets({"api_key": "k"}, key),
        updated_by=team["admin"],
    )
    with _client(monkeypatch) as client:
        _login(client, team["viewer_email"])
        listed = client.get(f"/api/v1/integrations?workspace_id={ws}")
    assert listed.status_code == 200, listed.text
    assert "VALUE" not in listed.text
    [app] = [i for i in listed.json()["items"] if i["port"] == "llm"]
    assert app["settings"] == {"base_url": shown, "models_by_stage": {"brief": "m"}}


def test_event_of_a_corrected_address_holds_no_user_part(
    team: dict[str, Any], db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    ws = team["workspace_id"]
    outside = type("Outside", (), {"Settings": create_model("Settings", proxy=(str, ""))})
    monkeypatch.setattr(services, "get_plugin", lambda port, plugin: outside)
    monkeypatch.setattr(
        "engine.integrations.credentials.discover_plugins",
        lambda port: {port: {"outside": outside}},
    )
    row = {"workspace_id": ws, "port": "publisher", "plugin": "outside"}
    db.upsert_workspace_integration(
        db_conn,
        **row,
        settings={"proxy": "socks5://user:VALUE@proxy.example.com"},
        secrets=None,
        updated_by=team["admin"],
    )
    services.save_integration(
        db_conn, **row, user_id=team["admin"], settings={"proxy": "socks5://proxy.example.com"}
    )
    [event] = db.list_events(db_conn, workspace_id=ws, event_type="settings.changed")
    assert "VALUE" not in json.dumps(event["payload"])
    assert event["payload"]["before"]["settings"] == {"proxy": "socks5://proxy.example.com"}


@pytest.mark.parametrize(
    ("configured", "shown"),
    [
        ("http://user:VALUE@ai.example.com/v1", "http://ai.example.com/v1"),
        ("http://admin:/VALUE@ai.example.com/v1", "hidden address"),
    ],
)
def test_form_default_shows_no_user_part(
    monkeypatch: pytest.MonkeyPatch, configured: str, shown: str
) -> None:
    monkeypatch.setenv("OPENAI_BASE_URL", configured)
    [app] = [p for p in services.list_port_plugins()["llm"] if p["plugin"] == "openai_compat"]
    [address] = [f["default"] for f in app["fields"] if f["name"] == "base_url"]
    assert address == shown


@pytest.mark.parametrize(
    ("settings", "api_key", "reason"),
    [
        ({}, "VALUE-a\nVALUE-b", "A request header has a line break"),
        ({"base_url": "https://user:VALUE@search.example.com/news"}, "k", "is not supported"),
    ],
    ids=["header", "address"],
)
def test_run_repeats_no_part_of_a_refused_request(  # noqa: PLR0913
    db_conn: psycopg.Connection[Any],
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    key: str,
    settings: dict[str, Any],
    api_key: str,
    reason: str,
) -> None:
    ws, user, campaign = _setup_test_workspace_and_campaign(db_conn)
    db.create_source(
        db_conn,
        workspace_id=ws,
        name="Site",
        domain="optics.example.com",
        industry_pack="general",
        url="https://optics.example.com",
        fetch_mode="site_search",
        feed_url=None,
        tier=1,
        role="news",
        locales=["pt-BR"],
        topics=["lentes"],
        enabled=True,
    )
    apps: list[tuple[str, str, dict[str, Any], bytes | None]] = [
        ("llm", "fake", {}, None),
        ("news_search", "brave", settings, encrypt_secrets({"api_key": api_key}, key)),
    ]
    for port, plugin, stored, secrets in apps:
        db.upsert_workspace_integration(
            db_conn,
            workspace_id=ws,
            port=port,
            plugin=plugin,
            settings=stored,
            secrets=secrets,
            updated_by=user,
        )
    reports: list[BaseException] = []
    monkeypatch.setattr(
        "engine.observability.capture_exception", lambda exc, **kwargs: reports.append(exc)
    )
    run_id = _make_pipeline_run(db_conn, workspace_id=ws, campaign_id=campaign, user_id=user)
    with caplog.at_level("DEBUG"):
        pipeline.execute_run(db_conn, run_id, workspace_id=ws, offline=False)
    run = db.get_run(db_conn, workspace_id=ws, run_id=run_id)
    assert run is not None
    events = [e["payload"] for e in db.list_events(db_conn, workspace_id=ws)]
    kept = json.dumps([run, events], default=str)
    traces = "".join("".join(traceback.format_exception(exc)) for exc in reports)
    assert reason in kept + caplog.text
    assert "VALUE" not in kept + caplog.text + traces


@pytest.mark.parametrize(
    ("address", "destination", "reason"),
    [
        ("https://cms.example.com/in", "web\nVALUE", "A request header has a line break"),
        ("https://user:VALUE@cms.example.com/in", "web", "is not supported"),
    ],
    ids=["header", "address"],
)
def test_publish_repeats_no_part_of_a_refused_request(
    db_conn: psycopg.Connection[Any], key: str, address: str, destination: str, reason: str
) -> None:
    bed = _seed_pass_draft_bed(db_conn, f"refused-{uuid.uuid4().hex[:6]}")
    ids = {"workspace_id": bed["workspace_id"], "draft_id": bed["draft"]["id"]}
    db.upsert_workspace_integration(
        db_conn,
        workspace_id=bed["workspace_id"],
        port="publisher",
        plugin="http_webhook",
        settings={"endpoint_url": address},
        secrets=encrypt_secrets({"signing_secret": "s"}, key),
        updated_by=bed["creator_id"],
    )
    db_conn.execute("UPDATE drafts SET status = 'approved' WHERE id = %s", (ids["draft_id"],))
    result = services.publish_draft(
        db_conn, **ids, user_id=bed["creator_id"], destination=destination
    )
    assert result["status"] == "failed"
    assert reason in result["error"]
    assert "VALUE" not in result["error"]


def _save_secrets(  # noqa: PLR0913
    way: str,
    conn: psycopg.Connection[Any],
    who: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    secrets: dict[str, str],
) -> str:
    """Save the secrets of the AI app on one of the save paths; return the text of the error."""
    ws, admin = who["workspace_id"], who["admin"]
    app: dict[str, Any] = {"port": "llm", "plugin": "openrouter"}
    if way == "api":
        with _client(monkeypatch) as client:
            answer = client.put(
                "/api/v1/admin/integrations/llm",
                json={"workspace_id": str(ws), "plugin": "openrouter", "secrets": secrets},
                headers=_login(client, who["admin_email"]),
            )
        return "" if answer.status_code == 200 else str(answer.json())
    if way == "cli":
        args = ["--workspace-id", str(ws), "--user-id", str(admin), "--port", "llm"]
        args += ["--plugin", "openrouter", "--secrets", json.dumps(secrets)]
        assert _command(["integrations", "set", *args]) in (0, 1)
        return capsys.readouterr().err
    try:
        if way == "preset":
            services.apply_integration_preset(
                conn,
                workspace_id=ws,
                user_id=admin,
                preset_name="pro_cloud",
                port_overrides={"llm": {"secrets": secrets}},
            )
        elif way == "direct":
            set_workspace_integration(
                conn, workspace_id=ws, updated_by=admin, secrets=secrets, **app
            )
        else:
            services.save_integration(conn, workspace_id=ws, user_id=admin, settings=secrets, **app)
    except ValueError as exc:
        return str(exc)
    return ""


SAVE_PATHS = ["api", "cli", "preset", "direct", "settings"]


@pytest.mark.parametrize("way", SAVE_PATHS)
def test_secret_with_a_control_character_is_not_saved(  # noqa: PLR0913
    team: dict[str, Any],
    db_conn: psycopg.Connection[Any],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    cli_key: str,
    way: str,
) -> None:
    ws = team["workspace_id"]
    for cut in ("\n", "\r\n", "\0", "\x1b", "\x85", "\u2028"):
        secrets = {"api_key": f"VALUE-a{cut}VALUE-b"}
        text = _save_secrets(way, db_conn, team, monkeypatch, capsys, secrets)
        assert (
            "api_key: has a line break or another control character. Copy only the key" in text
        ), repr(cut)
        assert "VALUE" not in text
        assert db.get_workspace_integration(db_conn, workspace_id=ws, port="llm") is None


@pytest.mark.parametrize("way", SAVE_PATHS)
def test_one_line_break_at_the_end_of_a_pasted_secret_is_dropped(  # noqa: PLR0913
    team: dict[str, Any],
    db_conn: psycopg.Connection[Any],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    cli_key: str,
    way: str,
) -> None:
    for end in ("\n", "\r\n", "\r"):
        secrets = {"api_key": f"VALUE{end}"}
        assert _save_secrets(way, db_conn, team, monkeypatch, capsys, secrets) == ""
        row = db.get_workspace_integration(db_conn, workspace_id=team["workspace_id"], port="llm")
        assert row is not None
        assert decrypt_secrets(row["secrets"], cli_key) == {"api_key": "VALUE"}


@pytest.mark.parametrize("way", SAVE_PATHS)
def test_key_for_a_header_is_saved_only_as_a_header_can_hold_it(  # noqa: PLR0913
    team: dict[str, Any],
    db_conn: psycopg.Connection[Any],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    cli_key: str,
    way: str,
) -> None:
    ws = team["workspace_id"]
    for bad in ("VALUE\u200b", "VALUE\u2100", "VALU\u00c9"):
        text = _save_secrets(way, db_conn, team, monkeypatch, capsys, {"api_key": bad})
        assert "api_key: has a character that HTTP refuses. Copy only the key" in text, repr(bad)
        assert "VALU" not in text
        assert db.get_workspace_integration(db_conn, workspace_id=ws, port="llm") is None
    for padded in ("VALUE ", " VALUE", "\tVALUE\n\n"):
        secrets = {"api_key": padded}
        assert _save_secrets(way, db_conn, team, monkeypatch, capsys, secrets) == "", repr(padded)
        row = db.get_workspace_integration(db_conn, workspace_id=ws, port="llm")
        assert row is not None
        assert decrypt_secrets(row["secrets"], cli_key) == {"api_key": "VALUE"}


def test_secret_that_no_header_holds_keeps_its_characters(
    team: dict[str, Any], db_conn: psycopg.Connection[Any], key: str
) -> None:
    """A shared webhook secret must stay as the receiver has it."""
    ws = team["workspace_id"]
    app: dict[str, Any] = {"workspace_id": ws, "port": "publisher", "plugin": "http_webhook"}
    settings = {"endpoint_url": "https://h.example.com/in"}
    services.save_integration(
        db_conn,
        **app,
        user_id=team["admin"],
        settings=settings,
        secrets={"signing_secret": " VALU\u00c9 \n"},
    )
    row = db.get_workspace_integration(db_conn, workspace_id=ws, port="publisher")
    assert row is not None
    assert decrypt_secrets(row["secrets"], key) == {"signing_secret": " VALU\u00c9 "}
    with pytest.raises(ValueError, match="signing_secret: has a line break"):
        services.save_integration(
            db_conn,
            **app,
            user_id=team["admin"],
            settings=settings,
            secrets={"signing_secret": "VALUE\n\n"},
        )


@pytest.mark.parametrize(
    ("plugin", "name"),
    [(OpenRouterLLM, "OPENROUTER_API_KEY"), (UniversalOpenAILLM, "OPENAI_API_KEY")],
)
def test_key_of_the_operator_is_corrected_in_the_environment(
    monkeypatch: pytest.MonkeyPatch, plugin: Any, name: str
) -> None:
    base_url = "http://127.0.0.1:9/v1"

    def _build(**settings: Any) -> str:
        try:
            return str(plugin(plugin.Settings(base_url=base_url, **settings)).client.api_key)
        except ValueError as exc:
            return str(exc)

    monkeypatch.setenv(name, "VALUE-a\nVALUE-b")
    refused = "The key of the AI app has a line break or another character that HTTP refuses. "
    assert _build() == f"{refused}The operator must correct {name} in the environment."
    stored = _build(api_key=SecretStr("VALUE\u200b"))
    assert stored == f"{refused}An admin must save the app again with a corrected key."
    monkeypatch.setenv(name, "VALUE-env\n")
    assert _build() == "VALUE-env"
    assert _build(api_key=SecretStr(" VALUE ")) == "VALUE"


def test_secret_that_has_lines_keeps_them(
    team: dict[str, Any], db_conn: psycopg.Connection[Any], key: str
) -> None:
    app = {"workspace_id": team["workspace_id"], "port": "analytics_source", "plugin": "gsc"}
    lines = '{\r\n\t"private_key": "VALUE"\n}'
    services.save_integration(
        db_conn, **app, user_id=team["admin"], secrets={"service_account_json": f"{lines}\n"}
    )
    kept = _stored(db_conn, team["workspace_id"])["secrets"]
    assert decrypt_secrets(kept, key) == {"service_account_json": lines}
    text = ""
    try:
        services.save_integration(
            db_conn, **app, user_id=team["admin"], secrets={"service_account_json": "VALUE\0{}"}
        )
    except ValueError as exc:
        text = str(exc)
    assert text.startswith("Invalid settings: service_account_json: has a line break or another")


@pytest.mark.parametrize(
    ("plugin", "stored"),
    [
        ("openrouter", "VALUE-a\nVALUE-b"),
        ("openrouter", "VALUE\u2100"),
        ("openai_compat", "VALUE-a\nVALUE-b"),
        ("openai_compat", "VALUE\u2100"),
        ("ollama", "VALUE-a\nVALUE-b"),
    ],
)
def test_stored_ai_key_that_http_refuses_is_not_repeated(  # noqa: PLR0913
    db_conn: psycopg.Connection[Any],
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    key: str,
    plugin: str,
    stored: str,
) -> None:
    """The AI client puts the key in the text of its error, so Macy stops before the client."""
    ws, user, campaign = _setup_test_workspace_and_campaign(db_conn)
    for port, name, settings, secrets in (
        ("llm", plugin, {"base_url": "http://127.0.0.1:9/v1"}, {"api_key": stored}),
        ("news_search", "fake", {}, {}),
    ):
        db.upsert_workspace_integration(
            db_conn,
            workspace_id=ws,
            port=port,
            plugin=name,
            settings=settings,
            secrets=encrypt_secrets(secrets, key),
            updated_by=user,
        )
    reports: list[BaseException] = []
    monkeypatch.setattr(
        "engine.observability.capture_exception", lambda exc, **kwargs: reports.append(exc)
    )
    run_id = _make_pipeline_run(db_conn, workspace_id=ws, campaign_id=campaign, user_id=user)
    tested = ""
    with caplog.at_level("DEBUG"):
        pipeline.execute_run(db_conn, run_id, workspace_id=ws, offline=False)
        try:
            services.test_integration(db_conn, workspace_id=ws, user_id=user, port="llm")
        except ValueError as exc:
            tested = str(exc)
    run = db.get_run(db_conn, workspace_id=ws, run_id=run_id)
    assert run is not None
    events = [e["payload"] for e in db.list_events(db_conn, workspace_id=ws)]
    kept = json.dumps([run, events], default=str)
    traces = "".join("".join(traceback.format_exception(exc)) for exc in reports)
    assert run["status"] == "failed"
    assert "The key of the AI app has a line break" in run["error"]["message"]
    assert "The key of the AI app has a line break" in tested
    assert "VALUE" not in kept + caplog.text + traces + tested


def test_chat_work_with_a_stored_ai_key_that_http_refuses_ends_cleanly(
    db_conn: psycopg.Connection[Any], caplog: pytest.LogCaptureFixture, key: str
) -> None:
    """Research and scoring end their run as failed, and a draft import writes nothing."""
    ws, user, _campaign = _setup_test_workspace_and_campaign(db_conn)
    ids: dict[str, Any] = {"workspace_id": ws, "user_id": user}
    to_score = services.run_mcp_research(db_conn, offline=True, **ids)["run_id"]
    db.upsert_workspace_integration(
        db_conn,
        workspace_id=ws,
        port="llm",
        plugin="openrouter",
        settings={"base_url": "http://127.0.0.1:9/v1"},
        secrets=encrypt_secrets({"api_key": "VALUE-a\nVALUE-b"}, key),
        updated_by=user,
    )

    def _refused(call: Callable[..., Any], **kwargs: Any) -> str:
        try:
            call(db_conn, **ids, **kwargs)
        except ValueError as exc:
            return str(exc)
        return ""

    with caplog.at_level("DEBUG"):
        texts = [_refused(services.score_mcp_topics), _refused(services.run_mcp_research)]
        runs = db.list_runs(db_conn, workspace_id=ws)
        draft = {"markdown_text": "# Lenses\n\nA short text.", "deterministic_only": False}
        texts.append(_refused(services.import_external_draft, **draft))
    refused = (
        "The key of the AI app has a line break or another character that HTTP refuses. "
        "An admin must save the app again with a corrected key."
    )
    assert texts == [refused] * 3
    assert len(runs) == 2
    assert to_score in [run["id"] for run in runs]
    assert {run["status"] for run in runs} == {"failed"}
    assert db.list_runs(db_conn, workspace_id=ws) == runs
    assert db.list_drafts(db_conn, workspace_id=ws) == []
    events = db.list_events(db_conn, workspace_id=ws)
    assert [e["type"] for e in events].count("run.failed") == 2
    kept = json.dumps([runs, [e["payload"] for e in events]], default=str)
    assert "VALUE" not in kept + caplog.text + "".join(texts)


def test_keyword_chain_says_which_providers_it_takes(
    team: dict[str, Any], db_conn: psycopg.Connection[Any], key: str
) -> None:
    with pytest.raises(ValueError, match="^Invalid settings: providers: ") as refused:
        services.save_integration(
            db_conn,
            workspace_id=team["workspace_id"],
            user_id=team["admin"],
            port="keyword_provider",
            plugin="chain",
            settings={"providers": ["VALUE-name"]},
        )
    text = str(refused.value)
    assert "providers must be a non-empty list of distinct names from ['autocomplete'," in text
    assert "VALUE" not in text


def test_direct_store_refuses_settings_that_the_plugin_refuses(
    team: dict[str, Any], db_conn: psycopg.Connection[Any], key: str
) -> None:
    ws = team["workspace_id"]
    with pytest.raises(ValueError, match="refreshtoken") as refused:
        set_workspace_integration(
            db_conn,
            workspace_id=ws,
            port="analytics_source",
            plugin="gsc",
            settings={**SHOWN, "refreshtoken": "VALUE-two"},
            updated_by=team["admin"],
        )
    assert "VALUE" not in str(refused.value)
    assert db.get_workspace_integration(db_conn, workspace_id=ws, port="analytics_source") is None


def test_token_exchange_sends_the_stored_credentials(
    team: dict[str, Any],
    db_conn: psycopg.Connection[Any],
    monkeypatch: pytest.MonkeyPatch,
    key: str,
) -> None:
    ws = team["workspace_id"]
    login = {"client_secret": "VALUE-one", "refresh_token": "VALUE-two"}
    services.save_integration(
        db_conn,
        workspace_id=ws,
        user_id=team["admin"],
        port="analytics_source",
        plugin="gsc",
        settings=SHOWN,
        secrets=login,
    )
    forms: list[bytes] = []

    def _google(method: str, url: str, **kwargs: Any) -> SafeResponse:
        forms.append(kwargs.get("data") or b"")
        return SafeResponse(status_code=200, headers={}, content=b'{"access_token": "t"}')

    monkeypatch.setattr("engine.safe_http.safe_request", _google)
    tested = services.test_integration(
        db_conn, workspace_id=ws, user_id=team["admin"], port="analytics_source"
    )
    assert tested["ok"] is True
    assert b"client_secret=VALUE-one&refresh_token=VALUE-two" in forms[0]
    source = GSCAnalyticsSource.from_workspace_integration(db_conn, workspace_id=ws)
    assert source.is_configured() is True
    assert "VALUE" not in repr(source.settings)


def test_app_with_identifiers_as_setting_names_can_be_tested(
    team: dict[str, Any], db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    fields: dict[str, Any] = {"names": (dict[uuid.UUID, str], {})}
    outside = type(
        "Outside",
        (),
        {
            "Settings": create_model("Settings", **fields),
            "__init__": lambda self, settings: None,
            "healthcheck": lambda self: None,
        },
    )
    monkeypatch.setattr(services, "get_plugin", lambda port, plugin: outside)
    monkeypatch.setattr("engine.integrations.config.get_plugin", lambda port, plugin: outside)
    who = {"workspace_id": team["workspace_id"], "user_id": team["admin"], "port": "publisher"}
    names = {str(uuid.uuid4()): "one"}
    services.save_integration(db_conn, plugin="outside", settings={"names": names}, **who)
    assert services.test_integration(db_conn, **who)["ok"] is True


def test_encrypt_credentials_moves_values_once(
    team: dict[str, Any],
    db_conn: psycopg.Connection[Any],
    capsys: pytest.CaptureFixture[str],
    cli_key: str,
) -> None:
    ws = team["workspace_id"]
    stored = encrypt_secrets({"refresh_token": "VALUE-newer"}, cli_key)
    _put(db_conn, team, {**SHOWN, **CREDENTIALS}, stored)
    before = _stored(db_conn, ws)

    assert _command(["encrypt-credentials", "--check"]) == 1
    assert _stored(db_conn, ws) == before
    assert _command(["encrypt-credentials"]) == 0
    after = _stored(db_conn, ws)
    assert after["settings"] == SHOWN
    assert decrypt_secrets(after["secrets"], cli_key) == {
        **CREDENTIALS,
        "refresh_token": "VALUE-newer",
    }
    assert _command(["encrypt-credentials"]) == 0
    assert _stored(db_conn, ws) == after
    assert _command(["encrypt-credentials", "--check"]) == 0

    out = capsys.readouterr()
    fields = "client_secret, refresh_token, service_account_json"
    line = f"{ws} analytics_source gsc: {fields}"
    assert out.out.splitlines() == [
        line,
        "1 app(s) to encrypt, 0 failed",
        line,
        "1 app(s) encrypted, 0 failed",
        "0 app(s) encrypted, 0 failed",
        "0 app(s) to encrypt, 0 failed",
    ]
    assert "VALUE" not in out.out + out.err


def test_encrypt_credentials_reads_the_pocket_key_file(
    team: dict[str, Any],
    db_conn: psycopg.Connection[Any],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    cli_key: str,
) -> None:
    _put(db_conn, team, {**SHOWN, **CREDENTIALS})
    (tmp_path / ".macy_secrets.json").write_text(json.dumps({"APP_ENCRYPTION_KEY": cli_key}))
    monkeypatch.setenv("POCKET_MODE", "true")
    monkeypatch.setenv("MACY_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("APP_ENCRYPTION_KEY", "")
    assert _command(["encrypt-credentials"]) == 0
    row = _stored(db_conn, team["workspace_id"])
    assert decrypt_secrets(row["secrets"], cli_key) == CREDENTIALS


def test_encrypt_credentials_creates_no_pocket_key(  # noqa: PLR0913
    team: dict[str, Any],
    db_conn: psycopg.Connection[Any],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
    cli_key: str,
) -> None:
    _put(db_conn, team, {**SHOWN, **CREDENTIALS})
    before = _stored(db_conn, team["workspace_id"])
    monkeypatch.setenv("POCKET_MODE", "true")
    monkeypatch.setenv("MACY_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("APP_ENCRYPTION_KEY", "")
    assert _command(["encrypt-credentials"]) == 1
    assert "Start Studio first" in capsys.readouterr().err
    assert list(tmp_path.iterdir()) == []
    assert _stored(db_conn, team["workspace_id"]) == before


def test_encrypt_credentials_reports_an_untyped_credential(
    team: dict[str, Any],
    db_conn: psycopg.Connection[Any],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    cli_key: str,
) -> None:
    fields: dict[str, Any] = {"signing_key": (str, ""), "auth": (str, ""), "region": (str, "")}
    outside = type("Outside", (), {"Settings": create_model("Settings", **fields)})
    monkeypatch.setattr(
        "engine.integrations.credential_move.get_plugin", lambda port, plugin: outside
    )
    _put(db_conn, team, {"signing_key": "VALUE-key", "auth": "", "region": "r"})
    before = _stored(db_conn, team["workspace_id"])
    assert _command(["encrypt-credentials", "--check"]) == 1
    assert _command(["encrypt-credentials"]) == 1
    out = capsys.readouterr().out
    assert out.count("FAILED (Credentials not typed as SecretStr: signing_key)") == 2
    assert "VALUE" not in out
    assert _stored(db_conn, team["workspace_id"]) == before


@pytest.mark.parametrize(
    "address", ["https://user:VALUE@example.com/", "https://user:/VALUE@example.com/"]
)
def test_encrypt_credentials_reports_a_user_part_in_an_address(
    team: dict[str, Any],
    db_conn: psycopg.Connection[Any],
    capsys: pytest.CaptureFixture[str],
    cli_key: str,
    address: str,
) -> None:
    _put(db_conn, team, {**SHOWN, **CREDENTIALS, "site_url": address})
    before = _stored(db_conn, team["workspace_id"])
    assert _command(["encrypt-credentials", "--check"]) == 1
    assert _command(["encrypt-credentials"]) == 1
    out = capsys.readouterr().out
    assert out.count("FAILED (User name or password in an address: site_url)") == 2
    assert "VALUE" not in out
    assert _stored(db_conn, team["workspace_id"]) == before


def test_encrypt_credentials_moves_a_credential_that_is_an_address(
    team: dict[str, Any],
    db_conn: psycopg.Connection[Any],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    cli_key: str,
) -> None:
    fields: dict[str, Any] = {"dsn": (SecretStr, SecretStr("")), "site": (str, "")}
    outside = type("Outside", (), {"Settings": create_model("Settings", **fields)})
    monkeypatch.setattr(
        "engine.integrations.credential_move.get_plugin", lambda port, plugin: outside
    )
    dsn = "postgres://user:VALUE@db.example.com/x"
    _put(db_conn, team, {"dsn": dsn, "site": "https://example.com"})
    assert _command(["encrypt-credentials"]) == 0
    row = _stored(db_conn, team["workspace_id"])
    assert row["settings"] == {"site": "https://example.com"}
    assert decrypt_secrets(row["secrets"], cli_key) == {"dsn": dsn}
    assert "VALUE" not in capsys.readouterr().out


def test_encrypt_credentials_reports_a_row_it_cannot_change(
    team: dict[str, Any],
    db_conn: psycopg.Connection[Any],
    capsys: pytest.CaptureFixture[str],
    cli_key: str,
) -> None:
    other = services.create_workspace(db_conn, slug=f"cred-{uuid.uuid4().hex[:8]}", name="Other")
    good = {"workspace_id": other["workspace_id"], "admin": team["admin"]}
    foreign = encrypt_secrets({"refresh_token": "VALUE-old"}, Fernet.generate_key().decode())
    _put(db_conn, team, {**SHOWN, **CREDENTIALS}, foreign)
    _put(db_conn, good, {**SHOWN, **CREDENTIALS})
    db_conn.execute(
        "INSERT INTO workspace_integrations (workspace_id, port, plugin, settings, updated_by) "
        "VALUES (%s, 'publisher', 'gone', %s, %s)",
        (good["workspace_id"], Jsonb({"url": "VALUE-url"}), team["admin"]),
    )
    before = _stored(db_conn, team["workspace_id"])

    assert _command(["encrypt-credentials"]) == 1
    out = capsys.readouterr().out
    assert f"{team['workspace_id']} analytics_source gsc: FAILED (InvalidToken)" in out
    assert f"{good['workspace_id']} publisher gone: FAILED (" in out
    assert "1 app(s) encrypted, 2 failed" in out
    assert "VALUE" not in out
    assert _stored(db_conn, team["workspace_id"]) == before
    assert (
        decrypt_secrets(_stored(db_conn, good["workspace_id"])["secrets"], cli_key) == CREDENTIALS
    )


def _all_plugins() -> list[type[Any]]:
    """Every class with `Settings` in the package, also those that no port registers."""
    names = [m.name for m in pkgutil.iter_modules(integrations.__path__)]
    modules = [importlib.import_module(f"engine.integrations.{name}") for name in names]
    return [c for m in modules for c in vars(m).values() if hasattr(c, "Settings")]


def test_credential_fields_of_all_plugins_are_secrets() -> None:
    plugins = _all_plugins()
    assert {"GSCAnalyticsSource", "SerpRankTracker"} <= {p.__name__ for p in plugins}
    plain = {
        f"{plugin.__name__}.{name}"
        for plugin in plugins
        for name, field in plugin.Settings.model_fields.items()
        if re.search("key$|secret|token$|service_account|password", name)
        and "SecretStr" not in str(field.annotation)
    }
    assert plain == set()


def test_plugin_with_an_untyped_credential_is_not_saved(
    team: dict[str, Any],
    db_conn: psycopg.Connection[Any],
    monkeypatch: pytest.MonkeyPatch,
    key: str,
) -> None:
    ws = team["workspace_id"]
    fields: dict[str, Any] = {
        "login": (Annotated[SecretStr, "note"] | None, None),
        "signing_key": (str, ""),
        "auth": (str | None, None),
        "pin": (str, Field("", json_schema_extra={"format": "password"})),
        "code": (Annotated[str, Field(json_schema_extra={"format": "password"})] | None, None),
        "auth_mode": (Literal["basic", "bearer"], "basic"),
        "max_tokens": (int, 1),
        "token_url": (str, ""),
        "api_key": (SecretStr | None, None),
    }
    members = {
        "Settings": create_model("Settings", **fields),
        "plain_settings": ("token_url", "pin"),
    }
    outside = type("outside", (), members)
    monkeypatch.setattr(services, "get_plugin", lambda port, plugin: outside)
    with pytest.raises(ValueError, match="as SecretStr: auth, code, pin, signing_key$"):
        services.save_integration(
            db_conn,
            workspace_id=ws,
            user_id=team["admin"],
            port="analytics_source",
            plugin="outside",
        )
    assert db.get_workspace_integration(db_conn, workspace_id=ws, port="analytics_source") is None

    monkeypatch.setattr(
        "engine.integrations.credentials.discover_plugins",
        lambda port: {port: {"gsc": outside}},
    )
    _put(db_conn, team, {"signing_key": "VALUE-key", "pin": "VALUE-pin", "token_url": "t"})
    [app] = services.list_integrations(db_conn, workspace_id=ws, user_id=team["viewer"])
    assert app["settings"] == {"token_url": "t"}
    assert app["masked_secrets"] == {"signing_key": "********", "pin": "********"}


@pytest.mark.parametrize(
    ("error", "text"),
    [
        (lambda value: ValueError(f"bad {value}"), "region: refused by the plugin"),
        (
            lambda value: PydanticCustomError("own_type", "bad {value}", {"value": value}),
            "region: refused by the plugin",
        ),
        (
            lambda value: PydanticCustomError("string_type", "bad {value}", {"value": value}),
            "region: refused by the plugin",
        ),
        (lambda value: KeyError(value), "the plugin stopped with KeyError"),
    ],
)
def test_text_that_a_plugin_writes_about_a_setting_is_not_repeated(  # noqa: PLR0913
    team: dict[str, Any],
    db_conn: psycopg.Connection[Any],
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    error: Callable[[str], Exception],
    text: str,
) -> None:
    def _refuse(value: str) -> str:
        raise error(value)

    fields: dict[str, Any] = {"region": (Annotated[str, AfterValidator(_refuse)], "")}
    outside = type("Outside", (), {"Settings": create_model("Settings", **fields)})
    monkeypatch.setattr(services, "get_plugin", lambda port, plugin: outside)
    refused = ""
    try:
        services.save_integration(
            db_conn,
            workspace_id=team["workspace_id"],
            user_id=team["admin"],
            port="publisher",
            plugin="outside",
            settings={"region": "VALUE-r"},
        )
    except (ValueError, KeyError) as exc:
        refused = "".join(traceback.format_exception(exc, limit=0))
    assert f"InvalidSettings: Invalid settings: {text}\n" in refused
    assert "VALUE" not in refused + caplog.text
    where = (
        f"Settings: KeyError in {Path(__file__).name}, line {_refuse.__code__.co_firstlineno + 1}"
    )
    assert (where in caplog.text) == ("KeyError" in text)


@pytest.mark.parametrize(
    ("port", "plugin", "field", "address"),
    [
        ("publisher", "fake", "endpoint_url", "https://value-key.invalid/in"),
        ("publisher", "fake", "endpoint_url", "https://user:value/key@example.com/in"),
        ("publisher", "fake", "endpoint_url", "value-key:in"),
        ("publisher", "fake", "endpoint_url", "https://value\u2100.example.com/in"),
        ("llm", "openai_compat", "base_url", "ftp://user:value-key@example.com/v1"),
        ("llm", "openai_compat", "base_url", "https://user:value/key@example.com/v1"),
    ],
)
def test_refused_address_is_named_by_its_setting_only(  # noqa: PLR0913
    team: dict[str, Any],
    db_conn: psycopg.Connection[Any],
    monkeypatch: pytest.MonkeyPatch,
    key: str,
    port: str,
    plugin: str,
    field: str,
    address: str,
) -> None:
    def _resolve(host: str) -> None:
        if host.endswith(".invalid"):
            raise UnsafeURLError(f"Failed to resolve hostname {host}")

    monkeypatch.setattr("engine.safe_http.resolve_and_validate_host", _resolve)
    ws = team["workspace_id"]
    who = {"workspace_id": ws, "user_id": team["admin"], "port": port}
    app: dict[str, Any] = {"plugin": plugin, "settings": {field: address}}
    with pytest.raises(ValueError, match="URL") as saved:
        services.save_integration(db_conn, **who, **app, secrets={})
    assert db.get_workspace_integration(db_conn, workspace_id=ws, port=port) is None
    db.upsert_workspace_integration(
        db_conn,
        workspace_id=ws,
        port=port,
        **app,
        secrets=encrypt_secrets({"api_key": "k"}, key) if port == "llm" else None,
        updated_by=team["admin"],
    )
    with pytest.raises(ValueError, match="URL") as tested:
        services.test_integration(db_conn, **who)
    assert str(saved.value) == str(tested.value)
    assert str(saved.value).startswith(f"Unsafe URL in setting '{field}': ")
    assert "value" not in str(saved.value).lower()


def test_stored_settings_that_a_plugin_refuses_are_named_without_their_values(
    team: dict[str, Any],
    db_conn: psycopg.Connection[Any],
    monkeypatch: pytest.MonkeyPatch,
    key: str,
) -> None:
    ws = team["workspace_id"]
    _put(db_conn, team, {**SHOWN, "refreshtoken": "VALUE-two"})
    [app] = services.list_integrations(db_conn, workspace_id=ws, user_id=team["viewer"])
    assert app["settings"] == SHOWN
    with _client(monkeypatch) as client:
        hdrs = _login(client, team["admin_email"])
        tested = client.post(f"{APPS}/test", json={"workspace_id": str(ws)}, headers=hdrs)
    assert "refreshtoken" in tested.text
    assert "VALUE" not in tested.text
    with pytest.raises(ValueError, match="refreshtoken") as read:
        GSCAnalyticsSource.from_workspace_integration(db_conn, workspace_id=ws)
    assert "VALUE" not in str(read.value)


def test_failed_run_names_a_refused_setting_without_its_value(
    db_conn: psycopg.Connection[Any], key: str
) -> None:
    ws, user, campaign = _setup_test_workspace_and_campaign(db_conn)
    db.upsert_workspace_integration(
        db_conn,
        workspace_id=ws,
        port="news_search",
        plugin="brave",
        settings={"apikey": "VALUE-key"},
        secrets=None,
        updated_by=user,
    )
    run_id = _make_pipeline_run(db_conn, workspace_id=ws, campaign_id=campaign, user_id=user)
    try:
        pipeline.execute_run(db_conn, run_id, workspace_id=ws, offline=False)
    except ValueError as exc:
        pytest.fail(f"the run did not end: {type(exc).__name__}")
    run = db.get_run(db_conn, workspace_id=ws, run_id=run_id)
    assert run is not None
    [event] = db.list_events(db_conn, workspace_id=ws, event_type="run.failed")
    assert "apikey" in event["payload"]["error"]
    assert "VALUE" not in json.dumps([run["error"], event["payload"]])


def test_null_clears_a_credential_and_an_empty_text_keeps_it(
    team: dict[str, Any], db_conn: psycopg.Connection[Any], key: str
) -> None:
    ws = team["workspace_id"]
    _put(db_conn, team, SHOWN, encrypt_secrets(CREDENTIALS, key))
    services.save_integration(
        db_conn,
        workspace_id=ws,
        user_id=team["admin"],
        port="analytics_source",
        plugin="gsc",
        settings=SHOWN,
        secrets={"service_account_json": None, "client_secret": ""},
    )
    kept = {k: v for k, v in CREDENTIALS.items() if k != "service_account_json"}
    assert decrypt_secrets(_stored(db_conn, ws)["secrets"], key) == kept


def test_plugin_reads_a_credential_before_and_after_the_move(
    team: dict[str, Any], db_conn: psycopg.Connection[Any], cli_key: str
) -> None:
    ws = team["workspace_id"]
    _put(db_conn, team, {**SHOWN, **CREDENTIALS})

    def _read() -> dict[str, Any]:
        source = GSCAnalyticsSource.from_workspace_integration(db_conn, workspace_id=ws)
        return {n: getattr(source.settings, n).get_secret_value() for n in CREDENTIALS}

    assert _read() == CREDENTIALS
    assert _command(["encrypt-credentials"]) == 0
    assert _read() == CREDENTIALS
    events = db.list_events(
        db_conn, workspace_id=ws, event_type="integration.credentials_encrypted"
    )
    fields = sorted(CREDENTIALS)
    assert [e["payload"] for e in events] == [
        {"port": "analytics_source", "plugin": "gsc", "fields": fields}
    ]


@pytest.mark.parametrize(
    ("extra", "reason"),
    [
        ({"refreshtoken": "VALUE-typo"}, "Unknown settings: refreshtoken"),
        ({"auth_mode": "VALUE-mode"}, "Invalid settings: auth_mode: "),
    ],
)
def test_encrypt_credentials_names_settings_that_the_plugin_refuses(  # noqa: PLR0913
    team: dict[str, Any],
    db_conn: psycopg.Connection[Any],
    capsys: pytest.CaptureFixture[str],
    cli_key: str,
    extra: dict[str, Any],
    reason: str,
) -> None:
    _put(db_conn, team, {**SHOWN, **CREDENTIALS, **extra})
    before = _stored(db_conn, team["workspace_id"])
    assert _command(["encrypt-credentials", "--check"]) == 1
    assert _command(["encrypt-credentials"]) == 1
    out = capsys.readouterr().out
    assert f"FAILED ({reason}" in out
    assert "VALUE" not in out
    assert _stored(db_conn, team["workspace_id"]) == before


def test_encrypt_credentials_without_a_key_changes_nothing(
    team: dict[str, Any],
    db_conn: psycopg.Connection[Any],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    cli_key: str,
) -> None:
    _put(db_conn, team, {**SHOWN, **CREDENTIALS})
    before = _stored(db_conn, team["workspace_id"])
    monkeypatch.delenv("APP_ENCRYPTION_KEY")
    assert _command(["encrypt-credentials"]) == 1
    moved = capsys.readouterr()
    assert _command(["encrypt-credentials", "--check"]) == 1
    checked = capsys.readouterr()
    for err in (moved.err, checked.err):
        assert err.count("APP_ENCRYPTION_KEY is not set") == 1
    assert moved.out == ""
    assert "1 app(s) to encrypt, 0 failed" in checked.out
    assert _stored(db_conn, team["workspace_id"]) == before


def test_preset_and_inherited_app_show_no_stored_credential(
    db_conn: psycopg.Connection[Any], key: str
) -> None:
    parent, parent_slug = inheritance._workspace(db_conn, "cred-parent")
    child, child_slug = inheritance._workspace(db_conn, "cred-child")
    owner = services.add_workspace_owner(
        db_conn, workspace_slug=parent_slug, email=f"{uuid.uuid4().hex}@example.com"
    )["user"]
    services.add_workspace_owner(db_conn, workspace_slug=child_slug, email=owner["email"])
    user = owner["user_id"]
    db.upsert_workspace_integration(
        db_conn,
        workspace_id=parent,
        port="llm",
        plugin="openrouter",
        settings={"api_key": "VALUE-key"},
        secrets=None,
        updated_by=user,
    )
    services.set_integration_parent(
        db_conn, workspace_id=child, user_id=user, parent_workspace_id=parent, port="llm"
    )
    for ws in (parent, child):
        [app] = services.list_integrations(db_conn, workspace_id=ws, user_id=user)
        assert "VALUE" not in json.dumps(app, default=str)
        assert app["masked_secrets"] == {"api_key": "********"}
    services.apply_integration_preset(
        db_conn, workspace_id=parent, user_id=user, preset_name="pro_cloud"
    )
    row = db.get_workspace_integration(db_conn, workspace_id=parent, port="llm")
    assert row is not None
    assert "VALUE" not in json.dumps(row["settings"])
    assert decrypt_secrets(row["secrets"], key) == {"api_key": "VALUE-key"}
