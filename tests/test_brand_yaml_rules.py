"""Brand import: the role check and the YAML rules run before a value is built."""

from __future__ import annotations

from typing import Any

import psycopg
import pytest
import yaml

from engine import services
from tests import test_m16_01_admin_api as admin_api
from tests.test_m16_01_admin_api import _client, _login

team = admin_api.team
URL = "/api/v1/admin/brand/yaml"
VALID = "voice: Calm\npositioning: Practical help\n"
REFUSED = {
    "alias": ("voice: &a private-text\npositioning: *a\n", "Brand YAML cannot use YAML anchors"),
    "tag": ("voice: !!str private-text\n", "Brand YAML cannot use YAML tags"),
    "too many lists": (f"voice: {'[' * 10}{']' * 10}\n", "Brand YAML has more than 10 levels"),
}


@pytest.fixture
def loads(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    calls: list[str] = []
    real = yaml.load

    def _load(stream: Any, Loader: Any) -> Any:  # noqa: N803 - the name of the PyYAML argument
        calls.append(str(stream))
        return real(stream, Loader)

    monkeypatch.setattr(yaml, "load", _load)
    return calls


def _import(client: Any, email: str, workspace_id: Any, text: str) -> Any:
    body = {"workspace_id": str(workspace_id), "yaml_text": text}
    return client.post(URL, json=body, headers=_login(client, email))


@pytest.mark.parametrize("name", REFUSED)
def test_refused_before_a_value_is_built(
    team: dict[str, Any],  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
    loads: list[str],
    name: str,
) -> None:
    text, rule = REFUSED[name]
    with _client(monkeypatch) as client:
        answer = _import(client, team["admin_email"], team["workspace_id"], text)
    assert loads == []
    assert answer.status_code == 400
    assert answer.json()["user_message"].startswith(rule)


def test_long_text_is_refused(
    team: dict[str, Any],  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
    loads: list[str],
) -> None:
    longest = VALID + "#" * (100_000 - len(VALID))
    with _client(monkeypatch) as client:
        viewer, long, accepted = (
            _import(client, team[f"{who}_email"], team["workspace_id"], text)
            for who, text in (
                ("viewer", longest + "#"),
                ("admin", longest + "#"),
                ("admin", longest),
            )
        )
    assert [viewer.status_code, long.status_code, accepted.status_code] == [403, 400, 200]
    assert long.json()["user_message"] == "Brand YAML is longer than 100000 characters."
    assert "Calm" not in viewer.text + long.text
    assert len(loads) == 1


@pytest.mark.parametrize("who", ["viewer", "editor", "not a member"])
def test_role_is_checked_first(
    team: dict[str, Any],  # noqa: F811
    db_conn: psycopg.Connection[Any],
    monkeypatch: pytest.MonkeyPatch,
    loads: list[str],
    who: str,
) -> None:
    workspace_id = team["workspace_id"]
    if who == "not a member":
        other = services.create_workspace(db_conn, slug=f"o-{workspace_id}"[:40], name="Other")
        db_conn.commit()
        workspace_id = other["workspace_id"]
    email = team["admin_email" if who == "not a member" else f"{who}_email"]
    loads.clear()  # a new workspace reads its pack files
    with _client(monkeypatch) as client:
        answer = _import(client, email, workspace_id, VALID)
    assert answer.status_code == 403
    assert loads == []


@pytest.mark.parametrize(
    ("text", "message"),
    [
        (
            "voice: a\npositioning: private-text: b",
            'Brand YAML is not valid (line 2). Put a value that contains ": " in quotes.',
        ),
        ("voice: [private-text]\n", "Brand field 'voice' is missing or not valid."),
        (
            VALID + "prohibited_phrases: ['private-text(']\n",
            "Brand field 'prohibited_phrases' is missing or not valid.",
        ),
        (
            VALID + "prohibited_phrases: ['a{99999999999999999999}']\n",
            "Brand field 'prohibited_phrases' is missing or not valid.",
        ),
        (
            VALID + f"prohibited_phrases: ['{'(' * 3000}{')' * 3000}']\n",
            "Brand field 'prohibited_phrases' is missing or not valid.",
        ),
        ("private-text", "Brand fixture must be a YAML mapping"),
        (
            VALID + 'brand_name: "private-text\\0"\n',
            "Brand YAML has a character that Macy cannot save.",
        ),
        (
            VALID + "schema_version: 9223372036854775808\n",
            "Brand field 'schema_version' is missing or not valid.",
        ),
        (VALID + "voice: private-text\n", "Brand YAML has the same key twice in one map."),
    ],
)
def test_error_names_the_rule_and_not_the_value(
    team: dict[str, Any],  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
    text: str,
    message: str,
) -> None:
    with _client(monkeypatch) as client:
        monkeypatch.setattr(client._transport, "raise_server_exceptions", False)
        answer = _import(client, team["admin_email"], team["workspace_id"], text)
        saved = client.get(f"/api/v1/brand?workspace_id={team['workspace_id']}").json()["brand"]
    assert answer.status_code == 400
    assert answer.json()["user_message"] == message
    assert saved is None
