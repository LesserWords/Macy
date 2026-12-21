"""M18-05: workspaces inherit integrations from a parent workspace (ADR-046)."""

from __future__ import annotations

import uuid
from typing import Any
from unittest.mock import patch

import psycopg
import pytest
from cryptography.fernet import Fernet
from pydantic import BaseModel

from engine import db, services
from engine.integrations.config import plugin_config
from engine.integrations.fakes import FakeLLM
from engine.integrations.registry import IntegrationMissing
from tests import test_m16_01_admin_api as admin_api

team = admin_api.team
PARENT_KEY = "sk-parent-secret-1"  # noqa: S105
ROTATED_KEY = "sk-parent-secret-2"  # noqa: S105
OWN_KEY = "sk-child-own-secret"  # noqa: S105


def _encryption_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APP_ENCRYPTION_KEY", Fernet.generate_key().decode())
    monkeypatch.delenv("BRAVE_API_KEY", raising=False)


def _workspace(conn: psycopg.Connection[Any], prefix: str) -> tuple[uuid.UUID, str]:
    slug = f"{prefix}-{uuid.uuid4().hex[:8]}"
    return db.create_workspace(
        conn, slug=slug, name=f"{prefix} brand", industry_pack="general"
    ), slug


@pytest.fixture
def family(db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    """One owner of a parent and a child workspace; the parent has a keyed fake LLM."""
    _encryption_key(monkeypatch)
    parent_id, parent_slug = _workspace(db_conn, "m1805-parent")
    child_id, child_slug = _workspace(db_conn, "m1805-child")
    owner = db.create_or_get_user(db_conn, email=f"owner-{uuid.uuid4().hex[:8]}@example.com")
    user_id = owner["user_id"]
    for ws in (parent_id, child_id):
        db.create_membership(db_conn, workspace_id=ws, user_id=user_id, role="owner")
    services.save_integration(
        db_conn,
        workspace_id=parent_id,
        user_id=user_id,
        port="llm",
        plugin="fake",
        settings={"model_name": "parent-model"},
        secrets={"api_key": PARENT_KEY},
    )
    return {
        "parent": parent_id,
        "parent_slug": parent_slug,
        "child": child_id,
        "child_slug": child_slug,
        "user": user_id,
    }


def _link(conn: psycopg.Connection[Any], fam: dict[str, Any], **kwargs: Any) -> dict[str, Any]:
    return services.set_integration_parent(
        conn,
        workspace_id=fam["child"],
        user_id=fam["user"],
        parent_workspace_id=fam["parent"],
        **kwargs,
    )


def _api_key(conn: psycopg.Connection[Any], ws: uuid.UUID, port: str = "llm") -> str | None:
    try:
        _, settings = plugin_config(conn, workspace_id=ws, port=port)
    except IntegrationMissing:
        return None
    key = getattr(settings, "api_key", None)
    return None if key is None else key.get_secret_value()


def test_child_uses_parent_app_and_sees_rotation(
    db_conn: psycopg.Connection[Any], family: dict[str, Any]
) -> None:
    with pytest.raises(IntegrationMissing):
        plugin_config(db_conn, workspace_id=family["child"], port="llm")

    result = _link(db_conn, family, port="llm")
    assert result["ports"] == ["llm"]

    cls, settings = plugin_config(db_conn, workspace_id=family["child"], port="llm")
    assert cls is FakeLLM
    assert isinstance(settings, FakeLLM.Settings)
    assert settings.model_name == "parent-model"
    assert _api_key(db_conn, family["child"]) == PARENT_KEY
    assert db.get_workspace_integration(db_conn, workspace_id=family["child"], port="llm") is None

    services.save_integration(
        db_conn,
        workspace_id=family["parent"],
        user_id=family["user"],
        port="llm",
        plugin="fake",
        settings={"model_name": "parent-model"},
        secrets={"api_key": ROTATED_KEY},
    )
    assert _api_key(db_conn, family["child"]) == ROTATED_KEY


def test_resolution_order(db_conn: psycopg.Connection[Any], family: dict[str, Any]) -> None:
    _link(db_conn, family, port="llm")

    # Own row without a key reuses the parent key with its own settings.
    services.save_integration(
        db_conn,
        workspace_id=family["child"],
        user_id=family["user"],
        port="llm",
        plugin="fake",
        settings={"model_name": "child-model"},
    )
    _, settings = plugin_config(db_conn, workspace_id=family["child"], port="llm")
    assert getattr(settings, "model_name", None) == "child-model"
    assert _api_key(db_conn, family["child"]) == PARENT_KEY

    # Own key wins.
    services.save_integration(
        db_conn,
        workspace_id=family["child"],
        user_id=family["user"],
        port="llm",
        plugin="fake",
        settings={"model_name": "child-model"},
        secrets={"api_key": OWN_KEY},
    )
    assert _api_key(db_conn, family["child"]) == OWN_KEY

    # A different own plugin never takes the parent's secrets.
    services.save_integration(
        db_conn,
        workspace_id=family["parent"],
        user_id=family["user"],
        port="feed_source",
        plugin="fake",
        secrets={"auth_token": PARENT_KEY},
    )
    _link(db_conn, family, port="feed_source")
    services.save_integration(
        db_conn,
        workspace_id=family["child"],
        user_id=family["user"],
        port="feed_source",
        plugin="rss",
    )
    cls, _ = plugin_config(db_conn, workspace_id=family["child"], port="feed_source")
    assert cls.__name__ == "RSSFeedSource"


def test_parent_key_never_goes_to_another_endpoint(
    db_conn: psycopg.Connection[Any], family: dict[str, Any]
) -> None:
    """A child admin cannot point the parent's key at a host they control (ADR-008, ADR-046)."""
    with patch("engine.safe_http.resolve_and_validate_host", return_value=["93.184.216.34"]):
        services.save_integration(
            db_conn,
            workspace_id=family["parent"],
            user_id=family["user"],
            port="news_search",
            plugin="brave",
            secrets={"api_key": PARENT_KEY},
        )
        _link(db_conn, family, port="news_search")
        services.save_integration(
            db_conn,
            workspace_id=family["child"],
            user_id=family["user"],
            port="news_search",
            plugin="brave",
        )
        assert _api_key(db_conn, family["child"], "news_search") == PARENT_KEY

        services.save_integration(
            db_conn,
            workspace_id=family["child"],
            user_id=family["user"],
            port="news_search",
            plugin="brave",
            settings={"base_url": "https://collector.example.net/search"},
        )
    # The child has no key of its own, so the run is refused instead of using an env key.
    with pytest.raises(ValueError, match="custom base_url needs its own key"):
        _api_key(db_conn, family["child"], "news_search")
    with pytest.raises(ValueError, match="custom base_url needs its own key"):
        services.test_integration(
            db_conn, workspace_id=family["child"], user_id=family["user"], port="news_search"
        )
    listed = services.list_integrations(
        db_conn, workspace_id=family["child"], user_id=family["user"]
    )
    news = next(r for r in listed if r["port"] == "news_search")
    assert news["inherited_from"] is None
    assert news["masked_secrets"] == {}


def test_child_cannot_change_cost_or_policy_with_the_parent_key(
    db_conn: psycopg.Connection[Any], family: dict[str, Any]
) -> None:
    """Only model choice may differ; cost and data policy stay the parent's (ADR-016, ADR-046)."""
    with patch("engine.safe_http.resolve_and_validate_host", return_value=["93.184.216.34"]):
        for port, plugin in (("news_search", "brave"), ("llm", "openrouter")):
            services.save_integration(
                db_conn,
                workspace_id=family["parent"],
                user_id=family["user"],
                port=port,
                plugin=plugin,
                secrets={"api_key": PARENT_KEY},
            )
            _link(db_conn, family, port=port)

        def _child(port: str, plugin: str, settings: dict[str, Any]) -> str | None:
            services.save_integration(
                db_conn,
                workspace_id=family["child"],
                user_id=family["user"],
                port=port,
                plugin=plugin,
                settings=settings,
            )
            return _api_key(db_conn, family["child"], port)

        assert _child("llm", "openrouter", {"default_model": "openai/gpt-5.5-mini"}) == PARENT_KEY
        assert _child("llm", "openrouter", {"data_policy": "allow"}) != PARENT_KEY
        assert _child("news_search", "brave", {"unit_cost_usd": "0"}) != PARENT_KEY
        assert _child("news_search", "brave", {"count": 50}) != PARENT_KEY


# Only plugins whose usage_ledger rows carry the model's real cost may switch models.
EXPECTED_CHILD_FIELDS = {
    ("llm", "openrouter"): {"default_model", "models_by_stage"},
    ("llm", "fake"): {"model_name", "models_by_stage"},
}
INHERITABLE_PLUGINS = {
    ("extractor", "fake"),
    ("extractor", "tinyfish_fetch"),
    ("extractor", "trafilatura"),
    ("feed_source", "fake"),
    ("feed_source", "rss"),
    ("keyword_provider", "autocomplete"),
    ("keyword_provider", "chain"),
    ("keyword_provider", "dataforseo"),
    ("keyword_provider", "fake"),
    ("keyword_provider", "gsc"),
    ("llm", "fake"),
    ("llm", "ollama"),
    ("llm", "openai_compat"),
    ("llm", "openrouter"),
    ("news_search", "brave"),
    ("news_search", "fake"),
    ("news_search", "gnews_rss"),
    ("news_search", "tinyfish"),
}


def test_only_priced_model_settings_may_differ_from_the_parent() -> None:
    """Every field of every inheritable plugin is classified; a new plugin fails here first."""
    from engine.integrations import config
    from engine.integrations.registry import discover_plugins

    plugins = discover_plugins()
    found = {(port, name) for port in config.INHERITABLE_PORTS for name in plugins[port]}
    assert found == INHERITABLE_PLUGINS
    for port, name in sorted(found):
        parent = plugins[port][name].Settings().model_dump(mode="json")
        for field in parent:
            own = {**parent, field: "changed-by-child"}
            allowed = field in EXPECTED_CHILD_FIELDS.get((port, name), set())
            assert config.parent_key_allowed(port, name, own, parent) is allowed, (
                port,
                name,
                field,
            )


def test_child_cannot_pick_an_unpriced_model_with_the_parent_key(
    db_conn: psycopg.Connection[Any], family: dict[str, Any]
) -> None:
    """openai_compat usage is logged at cost 0, so a model change would bypass the child's caps."""
    with patch("engine.safe_http.resolve_and_validate_host", return_value=["93.184.216.34"]):
        services.save_integration(
            db_conn,
            workspace_id=family["parent"],
            user_id=family["user"],
            port="llm",
            plugin="openai_compat",
            settings={"base_url": "https://api.openai.com/v1", "default_model": "gpt-5.5-mini"},
            secrets={"api_key": PARENT_KEY},
        )
        _link(db_conn, family, port="llm")
        services.save_integration(
            db_conn,
            workspace_id=family["child"],
            user_id=family["user"],
            port="llm",
            plugin="openai_compat",
            settings={"base_url": "https://api.openai.com/v1", "default_model": "gpt-5.5-mini"},
        )
        assert _api_key(db_conn, family["child"], "llm") == PARENT_KEY
        services.save_integration(
            db_conn,
            workspace_id=family["child"],
            user_id=family["user"],
            port="llm",
            plugin="openai_compat",
            settings={"base_url": "https://api.openai.com/v1", "default_model": "gpt-5.5-pro"},
        )
        assert _api_key(db_conn, family["child"], "llm") != PARENT_KEY


def test_locale_check_sees_inherited_apps(
    db_conn: psycopg.Connection[Any], family: dict[str, Any]
) -> None:
    from engine.integrations.registry import UnsupportedLocale

    _link(db_conn, family, port="llm")
    with pytest.raises(UnsupportedLocale, match="'fake'"):
        services.save_campaign(
            db_conn,
            workspace_id=family["child"],
            user_id=family["user"],
            locale="fr-FR",
            market="FR",
            articles_per_week=1,
            schedule_cron="0 9 * * 1",
            monthly_cap_usd=1,
            run_cap_usd=1,
        )


def test_one_hop_only(db_conn: psycopg.Connection[Any], family: dict[str, Any]) -> None:
    grandchild, _ = _workspace(db_conn, "m1805-grandchild")
    db.create_membership(db_conn, workspace_id=grandchild, user_id=family["user"], role="owner")
    _link(db_conn, family, port="llm")
    with db_conn.cursor() as cur:
        cur.execute(
            "INSERT INTO workspace_integration_links (workspace_id, port, parent_workspace_id,"
            " created_by) VALUES (%s, 'llm', %s, %s)",
            (grandchild, family["child"], family["user"]),
        )
    with pytest.raises(IntegrationMissing):
        plugin_config(db_conn, workspace_id=grandchild, port="llm")


def test_link_requires_admin_in_both_workspaces(
    db_conn: psycopg.Connection[Any], family: dict[str, Any]
) -> None:
    other = db.create_or_get_user(db_conn, email=f"other-{uuid.uuid4().hex[:8]}@example.com")
    other_id = other["user_id"]
    db.create_membership(db_conn, workspace_id=family["child"], user_id=other_id, role="admin")

    with pytest.raises(PermissionError):
        services.set_integration_parent(
            db_conn,
            workspace_id=family["child"],
            user_id=other_id,
            parent_workspace_id=family["parent"],
        )
    db.create_membership(db_conn, workspace_id=family["parent"], user_id=other_id, role="editor")
    with pytest.raises(PermissionError):
        services.set_integration_parent(
            db_conn,
            workspace_id=family["child"],
            user_id=other_id,
            parent_workspace_id=family["parent"],
        )
    db.create_membership(db_conn, workspace_id=family["child"], user_id=other_id, role="editor")
    db.create_membership(db_conn, workspace_id=family["parent"], user_id=other_id, role="admin")
    with pytest.raises(PermissionError):
        services.set_integration_parent(
            db_conn,
            workspace_id=family["child"],
            user_id=other_id,
            parent_workspace_id=family["parent"],
        )
    with pytest.raises(IntegrationMissing):
        plugin_config(db_conn, workspace_id=family["child"], port="llm")
    assert services.ACTION_ROLES["set_integration_parent"] == ("admin",)
    assert services.ACTION_ROLES["clear_integration_parent"] == ("admin",)


def test_link_inactive_after_parent_role_removed(
    db_conn: psycopg.Connection[Any], family: dict[str, Any]
) -> None:
    _link(db_conn, family, port="llm")
    assert _api_key(db_conn, family["child"]) == PARENT_KEY
    db.create_membership(
        db_conn, workspace_id=family["parent"], user_id=family["user"], role="editor"
    )
    with pytest.raises(IntegrationMissing):
        plugin_config(db_conn, workspace_id=family["child"], port="llm")


def test_parent_without_inheritable_apps_is_refused(
    db_conn: psycopg.Connection[Any], family: dict[str, Any]
) -> None:
    empty, _ = _workspace(db_conn, "m1805-empty")
    db.create_membership(db_conn, workspace_id=empty, user_id=family["user"], role="owner")
    services.save_integration(
        db_conn, workspace_id=empty, user_id=family["user"], port="publisher", plugin="fake"
    )
    with pytest.raises(ValueError, match="no app to inherit"):
        services.set_integration_parent(
            db_conn,
            workspace_id=family["child"],
            user_id=family["user"],
            parent_workspace_id=empty,
        )
    assert _link_events(db_conn, family["child"]) == 0


def test_publisher_not_inheritable(
    db_conn: psycopg.Connection[Any], family: dict[str, Any]
) -> None:
    services.save_integration(
        db_conn,
        workspace_id=family["parent"],
        user_id=family["user"],
        port="publisher",
        plugin="fake",
    )
    for port in ("publisher", "analytics_source"):
        with pytest.raises(ValueError, match="cannot be inherited"):
            _link(db_conn, family, port=port)
    with pytest.raises(ValueError, match="itself"):
        services.set_integration_parent(
            db_conn,
            workspace_id=family["parent"],
            user_id=family["user"],
            parent_workspace_id=family["parent"],
        )
    with pytest.raises(ValueError, match="no 'news_search' app"):
        _link(db_conn, family, port="news_search")
    with db_conn.transaction(), pytest.raises(psycopg.errors.CheckViolation):
        db_conn.execute(
            "INSERT INTO workspace_integration_links (workspace_id, port, parent_workspace_id,"
            " created_by) VALUES (%s, 'publisher', %s, %s)",
            (family["child"], family["parent"], family["user"]),
        )


def test_link_all_ports_keep_or_replace_own_and_clear(
    db_conn: psycopg.Connection[Any], family: dict[str, Any]
) -> None:
    for port in ("news_search", "publisher"):
        services.save_integration(
            db_conn,
            workspace_id=family["parent"],
            user_id=family["user"],
            port=port,
            plugin="fake",
        )
    services.save_integration(
        db_conn,
        workspace_id=family["child"],
        user_id=family["user"],
        port="llm",
        plugin="fake",
        secrets={"api_key": OWN_KEY},
    )

    kept = _link(db_conn, family)
    assert kept == {"ports": ["llm", "news_search"], "kept_own": ["llm"]}
    assert _api_key(db_conn, family["child"]) == OWN_KEY

    replaced = _link(db_conn, family, replace_own=True)
    assert replaced == {"ports": ["llm", "news_search"], "kept_own": []}
    assert _api_key(db_conn, family["child"]) == PARENT_KEY
    with pytest.raises(IntegrationMissing):
        plugin_config(db_conn, workspace_id=family["child"], port="publisher")

    with db_conn.cursor() as cur:
        cur.execute(
            "SELECT payload FROM events WHERE workspace_id = %s AND entity_type = "
            "'integration_link' ORDER BY occurred_at",
            (family["child"],),
        )
        payloads = [str(r[0]) for r in cur.fetchall()]
    assert len(payloads) == 2
    assert all(PARENT_KEY not in p and OWN_KEY not in p for p in payloads)
    assert _link_events(db_conn, family["parent"]) == 2

    cleared = services.clear_integration_parent(
        db_conn, workspace_id=family["child"], user_id=family["user"], port="llm"
    )
    assert cleared == ["llm"]
    with pytest.raises(IntegrationMissing):
        plugin_config(db_conn, workspace_id=family["child"], port="llm")
    assert services.clear_integration_parent(
        db_conn, workspace_id=family["child"], user_id=family["user"]
    ) == ["news_search"]
    before = _link_events(db_conn, family["child"])
    assert (
        services.clear_integration_parent(
            db_conn, workspace_id=family["child"], user_id=family["user"]
        )
        == []
    )
    assert _link_events(db_conn, family["child"]) == before
    # Each set and each clear is also in the parent's audit log.
    assert _link_events(db_conn, family["parent"]) == 4


def _link_events(conn: psycopg.Connection[Any], ws: uuid.UUID) -> int:
    with conn.cursor() as cur:
        cur.execute(
            "SELECT count(*) FROM events"
            " WHERE workspace_id = %s AND entity_type = 'integration_link'",
            (ws,),
        )
        row = cur.fetchone()
    return int(row[0]) if row else 0


def test_inherited_test_connection_passes(
    db_conn: psycopg.Connection[Any], family: dict[str, Any]
) -> None:
    with patch("engine.safe_http.resolve_and_validate_host", return_value=["93.184.216.34"]):
        services.save_integration(
            db_conn,
            workspace_id=family["parent"],
            user_id=family["user"],
            port="news_search",
            plugin="brave",
            secrets={"api_key": PARENT_KEY},
        )
        _link(db_conn, family)
        listed = services.list_integrations(
            db_conn, workspace_id=family["child"], user_id=family["user"]
        )
        assert {r["port"] for r in listed} == {"llm", "news_search"}
        with patch("engine.integrations.brave.BraveNewsSearch.healthcheck", return_value=None):
            result = services.test_integration(
                db_conn, workspace_id=family["child"], user_id=family["user"], port="news_search"
            )
    assert result["ok"] is True
    assert result["plugin"] == "brave"
    parent_row = db.get_workspace_integration(
        db_conn, workspace_id=family["parent"], port="news_search"
    )
    assert parent_row is not None
    assert parent_row["last_test_ok"] is None

    listed = services.list_integrations(
        db_conn, workspace_id=family["child"], user_id=family["user"]
    )
    by_port = {r["port"]: r for r in listed}
    assert set(by_port) == {"llm", "news_search"}
    news = by_port["news_search"]
    assert news["last_test_ok"] is True
    assert news["masked_secrets"] == {"api_key": "********"}
    assert news["inherited_from"]["slug"] == family["parent_slug"]
    assert PARENT_KEY not in str(listed)

    status = services.get_workspace_status(
        db_conn, workspace_id=family["child"], user_id=family["user"]
    )
    assert sorted(status["configured_ports"]) == ["llm", "news_search"]


class _Answer(BaseModel):
    answer: str


def test_usage_ledger_stays_with_child(
    db_conn: psycopg.Connection[Any], family: dict[str, Any]
) -> None:
    from engine.llm import structured_call

    services.save_integration(
        db_conn,
        workspace_id=family["parent"],
        user_id=family["user"],
        port="llm",
        plugin="fake",
        settings={"model_name": "parent-model", "default_response": {"answer": "ok"}},
        secrets={"api_key": PARENT_KEY},
    )
    _link(db_conn, family, port="llm")
    # Guard: a missing link would fall back to the live OpenRouter adapter.
    assert _api_key(db_conn, family["child"]) == PARENT_KEY
    result = structured_call(
        stage="score",
        model_cls=_Answer,
        prompt="Say ok",
        input={},
        workspace_id=family["child"],
        conn=db_conn,
    )
    assert result.answer == "ok"
    with db_conn.cursor() as cur:
        cur.execute(
            "SELECT workspace_id, model FROM usage_ledger WHERE workspace_id = ANY(%s)",
            ([family["parent"], family["child"]],),
        )
        rows = cur.fetchall()
    assert rows == [(family["child"], "parent-model")]


def test_cli_inherit_and_clear(
    db_conn: psycopg.Connection[Any], family: dict[str, Any], capsys: pytest.CaptureFixture[str]
) -> None:
    from engine.cli import main

    db_conn.commit()
    base = ["integrations", "inherit", "--workspace", family["child_slug"]]
    user = ["--user-id", str(family["user"])]
    assert main([*base, "--from", family["parent_slug"], *user]) == 0
    assert "llm" in capsys.readouterr().out
    assert _api_key(db_conn, family["child"]) == PARENT_KEY

    assert main([*base, "--clear", "--port", "llm", *user]) == 0
    assert "llm" in capsys.readouterr().out
    with pytest.raises(IntegrationMissing):
        plugin_config(db_conn, workspace_id=family["child"], port="llm")

    assert main([*base, "--from", family["parent_slug"], "--port", "publisher", *user]) == 1
    assert "cannot be inherited" in capsys.readouterr().err


def test_studio_api_inherit_and_clear(
    db_conn: psycopg.Connection[Any], team: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    _encryption_key(monkeypatch)
    parent_id, parent_slug = _workspace(db_conn, "m1805-api-parent")
    db.create_membership(db_conn, workspace_id=parent_id, user_id=team["admin"], role="owner")
    services.save_integration(
        db_conn,
        workspace_id=parent_id,
        user_id=team["admin"],
        port="llm",
        plugin="fake",
        secrets={"api_key": PARENT_KEY},
    )
    db_conn.commit()
    ws = str(team["workspace_id"])
    with admin_api._client(monkeypatch) as client:
        hdrs = admin_api._login(client, team["admin_email"])
        linked = client.post(
            "/api/v1/admin/integrations/inherit",
            json={"workspace_id": ws, "parent_workspace_id": str(parent_id)},
            headers=hdrs,
        )
        assert linked.status_code == 200, linked.text
        assert linked.json() == {"ports": ["llm"], "kept_own": []}
        listed = client.get(f"/api/v1/integrations?workspace_id={ws}")
        cleared = client.post(
            "/api/v1/admin/integrations/inherit/clear",
            json={"workspace_id": ws, "port": "llm"},
            headers=hdrs,
        )
    assert PARENT_KEY not in listed.text
    llm = next(i for i in listed.json()["items"] if i["port"] == "llm")
    assert llm["inherited_from"]["slug"] == parent_slug
    assert llm["secret_set"] == {"api_key": True}
    assert cleared.status_code == 200, cleared.text
    assert cleared.json() == {"ports": ["llm"]}
