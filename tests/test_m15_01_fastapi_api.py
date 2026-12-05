"""M15-01 Red->Green tests: modular engine/api/ (macy[ui]), sessions, CSRF & plain errors."""

from __future__ import annotations

import sys
import tomllib
import uuid
from pathlib import Path
from typing import Any
from unittest.mock import patch

import psycopg
import pytest
from starlette.testclient import TestClient

from engine import auth, db, services
from engine.mcp.server import create_mcp_server


def _seed_studio_workspace(conn: psycopg.Connection[Any], tag: str) -> dict[str, Any]:
    slug = f"ws-ui-{tag}-{uuid.uuid4().hex[:8]}"
    ws_id = services.create_workspace(conn, slug=slug, name=f"Studio {tag}")["workspace_id"]
    email = f"marketer-{tag}-{uuid.uuid4().hex[:6]}@example.com"
    user_id = services.add_workspace_owner(conn, workspace_slug=slug, email=email)["user"][
        "user_id"
    ]
    password = "StudioPass!2026"  # noqa: S105
    db.set_user_password_hash(conn, user_id=user_id, password_hash=auth.hash_password(password))
    services.set_enabled_capabilities(
        conn,
        workspace_id=ws_id,
        user_id=user_id,
        enabled_capabilities=["core-compliance", "seo-audit", "editorial-pipeline", "remote-mcp"],
    )
    conn.commit()
    return {
        "workspace_id": ws_id,
        "slug": slug,
        "user_id": user_id,
        "email": email,
        "password": password,
    }


def test_core_zero_bloat_and_import_linter_contract(monkeypatch: pytest.MonkeyPatch) -> None:
    """macy[core] has zero web deps; stateless stdio imports zero FastAPI/engine.api."""
    pyproject = tomllib.loads(Path("pyproject.toml").read_text(encoding="utf-8"))
    core_deps = [d.lower() for d in pyproject["project"]["optional-dependencies"]["core"]]
    ui_deps = [d.lower() for d in pyproject["project"]["optional-dependencies"]["ui"]]
    assert not any("fastapi" in d or "uvicorn" in d for d in core_deps)
    assert any("fastapi" in d for d in ui_deps)
    assert any("uvicorn" in d for d in ui_deps)

    contracts = pyproject["tool"]["importlinter"]["contracts"]
    assert any("engine.api" in c.get("source_modules", []) for c in contracts)

    monkeypatch.delenv("DATABASE_URL", raising=False)
    for mod in list(sys.modules):
        if mod.startswith(("engine.api", "fastapi")):
            sys.modules.pop(mod, None)
    create_mcp_server(transport="stdio", stateless=True)
    assert "engine.api" not in sys.modules
    assert "fastapi" not in sys.modules


def test_fastapi_auth_session_csrf_and_plain_errors(
    db_conn: psycopg.Connection[Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Login issues HttpOnly session + CSRF; missing CSRF -> 403; domain errors -> plain JSON."""
    from engine.api.app import create_api_app

    bed = _seed_studio_workspace(db_conn, "auth")
    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.setenv("MACY_SESSION_SECRET", "test-studio-secret-32-chars-minimum")

    with TestClient(create_api_app()) as client:
        bad_login = client.post(
            "/api/v1/auth/login",
            json={"email": bed["email"], "password": "wrong-password"},
        )
        assert bad_login.status_code == 401
        err_json = bad_login.json()
        assert set(err_json.keys()) >= {"code", "user_message", "recovery_hint"}

        ok_login = client.post(
            "/api/v1/auth/login",
            json={"email": bed["email"], "password": bed["password"]},
        )
        assert ok_login.status_code == 200
        set_cookies = ok_login.headers.get_list("set-cookie")
        assert any("macy_session=" in c and "HttpOnly" in c for c in set_cookies)
        csrf_token = ok_login.cookies["macy_csrf"]

        me = client.get("/api/v1/auth/me")
        assert me.status_code == 200
        assert me.json()["user"]["email"] == bed["email"]

        # Mutating call without X-CSRF-Token fails closed with 403
        no_csrf = client.post(
            "/api/v1/mcp/tokens",
            json={"workspace_id": str(bed["workspace_id"]), "name": "NoCSRF"},
        )
        assert no_csrf.status_code == 403
        assert no_csrf.json()["code"] == "CSRF_INVALID"

        # Budget cap exception maps cleanly to plain-language 402 JSON
        budget_exc_cls = services.MCP_BUDGET_EXCEPTIONS[0]
        with patch(
            "engine.services.create_user_mcp_token",
            side_effect=budget_exc_cls(10.0, 10.0, 12.0),
        ):
            cap_resp = client.post(
                "/api/v1/mcp/tokens",
                headers={"X-CSRF-Token": csrf_token},
                json={"workspace_id": str(bed["workspace_id"]), "name": "CapHit"},
            )
        assert cap_resp.status_code == 402
        assert cap_resp.json()["code"] == "BUDGET_CAP_EXCEEDED"
        assert "recovery_hint" in cap_resp.json()

        logout = client.post("/api/v1/auth/logout", headers={"X-CSRF-Token": csrf_token})
        assert logout.status_code == 200
        assert client.get("/api/v1/auth/me").status_code == 401


def test_fastapi_daily_endpoints_roundtrip(
    db_conn: psycopg.Connection[Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Exercise capabilities, home, ideas, drafts, url audit, and PAT tokens endpoints."""
    from engine.api.app import create_api_app

    bed = _seed_studio_workspace(db_conn, "daily")
    ws_id = bed["workspace_id"]
    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.setenv("MACY_SESSION_SECRET", "test-studio-secret-32-chars-minimum")

    with TestClient(create_api_app()) as client:
        login = client.post(
            "/api/v1/auth/login",
            json={"email": bed["email"], "password": bed["password"]},
        )
        csrf = login.cookies["macy_csrf"]
        hdrs = {"X-CSRF-Token": csrf}

        caps = client.get(f"/api/v1/capabilities?workspace_id={ws_id}")
        assert caps.status_code == 200
        assert "remote-mcp" in caps.json()["enabled_capabilities"]

        home = client.get(f"/api/v1/home?workspace_id={ws_id}")
        assert home.status_code == 200
        assert home.json()["workspace"]["slug"] == bed["slug"]

        ideas = client.get(f"/api/v1/ideas?workspace_id={ws_id}")
        assert ideas.status_code == 200
        assert isinstance(ideas.json()["items"], list)

        drafts = client.get(f"/api/v1/drafts?workspace_id={ws_id}")
        assert drafts.status_code == 200
        assert isinstance(drafts.json()["items"], list)

        fake_html = (
            "<html><head><title>Studio Test</title>"
            "<meta name='description' content='SEO audit test page.'></head>"
            "<body><h1>Studio</h1></body></html>"
        )
        fake_resp = type(
            "_Resp",
            (),
            {
                "status_code": 200,
                "text": fake_html,
                "content": fake_html.encode("utf-8"),
                "headers": {"content-type": "text/html"},
                "url": "https://example.com/studio",
            },
        )()
        with patch("engine.safe_http.safe_request", return_value=fake_resp):
            audit = client.post(
                "/api/v1/audits/url",
                headers=hdrs,
                json={"workspace_id": str(ws_id), "url": "https://example.com/studio"},
            )
        assert audit.status_code == 200
        assert audit.json()["ok"] is True

        created_pat = client.post(
            "/api/v1/mcp/tokens",
            headers=hdrs,
            json={"workspace_id": str(ws_id), "name": "Studio PAT"},
        )
        assert created_pat.status_code == 201
        tok_id = created_pat.json()["token"]["id"]

        listed_pats = client.get(f"/api/v1/mcp/tokens?workspace_id={ws_id}")
        assert listed_pats.status_code == 200
        assert len(listed_pats.json()["items"]) == 1

        revoked_pat = client.delete(
            f"/api/v1/mcp/tokens/{tok_id}?workspace_id={ws_id}",
            headers=hdrs,
        )
        assert revoked_pat.status_code == 200
        assert client.get("/healthz").json() == {"status": "ok"}

        # Exercise decision endpoints (with mocked service calls)
        with patch("engine.services.decide_topic", return_value={"ok": True, "status": "approved"}):
            dec_idea = client.post(
                f"/api/v1/ideas/{uuid.uuid4()}/decide",
                headers=hdrs,
                json={"workspace_id": str(ws_id), "decision": "approved"},
            )
            assert dec_idea.status_code == 200
        with patch("engine.services.decide_draft", return_value={"ok": True, "status": "approved"}):
            dec_draft = client.post(
                f"/api/v1/drafts/{uuid.uuid4()}/decide",
                headers=hdrs,
                json={"workspace_id": str(ws_id), "decision": "approved"},
            )
            assert dec_draft.status_code == 200

        # LookupError -> 404, ValueError -> 400
        with patch("engine.services.list_draft_reviews", side_effect=LookupError("missing")):
            assert client.get(f"/api/v1/drafts?workspace_id={ws_id}").status_code == 404
        with patch("engine.services.list_draft_reviews", side_effect=ValueError("bad limit")):
            assert client.get(f"/api/v1/drafts?workspace_id={ws_id}").status_code == 400


def test_fastapi_session_token_and_prod_secret_guards(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify tampered/malformed/expired tokens and fail-closed production secret check."""
    import base64

    from engine.api import deps
    from engine.api.errors import PlainAPIError

    monkeypatch.setenv("MACY_SESSION_SECRET", "test-studio-secret-32-chars-minimum")
    assert deps.verify_session_token(None) is None
    assert deps.verify_session_token("bad.sig") is None
    expired = deps.sign_session_token(user_id=uuid.uuid4(), email="a@b.com", ttl_seconds=-10)
    assert deps.verify_session_token(expired) is None

    # Valid signature over non-JSON payload returns None
    import hashlib
    import hmac

    bad_b64 = base64.urlsafe_b64encode(b"not-json").rstrip(b"=").decode("ascii")
    sig = hmac.new(
        b"test-studio-secret-32-chars-minimum", bad_b64.encode("ascii"), hashlib.sha256
    ).hexdigest()
    assert deps.verify_session_token(f"{bad_b64}.{sig}") is None

    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.delenv("MACY_SESSION_SECRET", raising=False)
    monkeypatch.delenv("APP_ENCRYPTION_KEY", raising=False)
    dev_tok = deps.sign_session_token(user_id=uuid.uuid4(), email="dev@b.com")
    assert deps.verify_session_token(dev_tok) is not None

    monkeypatch.setenv("APP_ENV", "production")
    with pytest.raises(PlainAPIError) as exc_info:
        deps.sign_session_token(user_id=uuid.uuid4(), email="a@b.com")
    assert exc_info.value.code == "CONFIG_ERROR"


def test_static_web_dist_and_dockerfile_multi_stage(tmp_path: Path) -> None:
    """FastAPI serves prebuilt web/dist and Dockerfile excludes Node from runtime."""
    from engine.api.app import create_api_app

    dockerfile = Path("infra/Dockerfile").read_text(encoding="utf-8")
    assert "AS web-builder" in dockerfile
    runtime_section = dockerfile.split("AS runtime", maxsplit=1)[1]
    assert "nodejs" not in runtime_section.lower()
    assert "COPY --from=web-builder" in runtime_section

    dist_dir = tmp_path / "dist"
    dist_dir.mkdir()
    (dist_dir / "index.html").write_text('<html><body><div id="root"></div></body></html>')
    with TestClient(create_api_app(static_dir=dist_dir)) as client:
        resp = client.get("/studio/")  # ADR-041 §3
        assert resp.status_code == 200
        assert '<div id="root">' in resp.text
