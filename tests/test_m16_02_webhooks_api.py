"""M16-02 Red->Green tests: Studio Webhooks (#28)."""

from __future__ import annotations

import uuid
from typing import Any

import psycopg
import pytest
from cryptography.fernet import Fernet

from engine import events
from engine.safe_http import SafeResponse
from tests import test_m16_01_admin_api as admin_api

team = admin_api.team
HOOK = "https://hooks.example.com/macy"


def test_webhooks_create_list_resend_and_delete(
    team: dict[str, Any], db_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("APP_ENCRYPTION_KEY", Fernet.generate_key().decode())
    monkeypatch.setattr("engine.safe_http.resolve_and_validate_host", lambda host: None)
    sent: list[str] = []

    def _post(method: str, url: str, **kwargs: Any) -> SafeResponse:
        sent.append(url)
        return SafeResponse(status_code=200, headers={}, content=b"")

    monkeypatch.setattr("engine.safe_http.safe_request", _post)
    ws = str(team["workspace_id"])
    q = f"?workspace_id={ws}"
    with admin_api._client(monkeypatch) as client:
        hdrs = admin_api._login(client, team["admin_email"])
        created = client.post(
            "/api/v1/admin/webhooks",
            json={"workspace_id": ws, "url": HOOK, "event_types": ["topic.decided"]},
            headers=hdrs,
        )
        assert created.status_code == 201, created.text
        secret = created.json()["secret"]
        assert secret.startswith("whsec_")
        sub_id = created.json()["subscription"]["id"]

        listed = client.get(f"/api/v1/webhooks{q}")
        assert secret not in listed.text
        assert [(s["url"], s["event_types"], s["enabled"]) for s in listed.json()["items"]] == [
            (HOOK, ["topic.decided"], True)
        ]

        events.emit(
            db_conn,
            workspace_id=team["workspace_id"],
            event_type="topic.decided",
            entity_type="opportunity",
            entity_id=uuid.uuid4(),
            payload={"decision": "approved"},
            actor_user_id=team["admin"],
        )
        db_conn.commit()
        deliveries = client.get(f"/api/v1/webhooks/deliveries{q}").json()["items"]
        assert [(d["event_type"], d["subscription_url"]) for d in deliveries] == [
            ("topic.decided", HOOK)
        ]

        resent = client.post(
            f"/api/v1/admin/webhooks/{sub_id}/deliveries/{deliveries[0]['event_id']}/resend",
            json={"workspace_id": ws},
            headers=hdrs,
        )
        assert resent.status_code == 200, resent.text
        assert resent.json()["status"] == "delivered"
        assert sent == [HOOK]

        gone = client.delete(f"/api/v1/admin/webhooks/{sub_id}{q}", headers=hdrs)
        assert gone.status_code == 200
        assert client.get(f"/api/v1/webhooks{q}").json()["items"] == []
