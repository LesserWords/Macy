"""H2-04 abuse-case contracts: tenant isolation and identity proof (ADR-037, ADR-042, #43)."""

from __future__ import annotations

import uuid
from typing import Any

import psycopg
import pytest

from engine import services
from tests.contracts.harness import (
    CREDENTIAL_WRITERS,
    call_as,
    callers_outside_services,
    credential_writers,
    workspace_actions,
)

PW_PROBE = f"probe-{uuid.uuid4().hex}"
INVITE_PROBE = f"invite-{uuid.uuid4().hex}"
PROOFS = {"actor", "secret", "oauth-provider", "session", "sign-in", "operator", "first-boot"}


def _owner_workspace(conn: psycopg.Connection[Any], tag: str) -> tuple[uuid.UUID, uuid.UUID]:
    slug = f"ws-h2-04-{tag}-{uuid.uuid4().hex[:8]}"
    ws = services.create_workspace(conn, slug=slug, name=f"H2-04 {tag}")
    owner = services.add_workspace_owner(
        conn, workspace_slug=slug, email=f"{tag}-{uuid.uuid4().hex[:6]}@example.com"
    )["user"]["user_id"]
    return ws["workspace_id"], owner


def test_member_of_a_cannot_act_on_workspace_b(db_conn: psycopg.Connection[Any]) -> None:
    """Tenant isolation: every workspace action denies a member of another workspace first."""
    _, owner_a = _owner_workspace(db_conn, "a")
    ws_b, _ = _owner_workspace(db_conn, "b")
    leaked = []
    for name, fn in sorted(workspace_actions().items()):
        try:
            call_as(fn, db_conn, ws_b, owner_a)
        except PermissionError:
            continue
        except Exception as exc:  # noqa: BLE001 - any other outcome means work ran first
            leaked.append(f"{name}: {type(exc).__name__}")
        else:
            leaked.append(f"{name}: allowed")
    assert leaked == []


def test_every_credential_writer_is_classified() -> None:
    """Completeness: a new service that writes a credential fails until it has a proof kind."""
    found = credential_writers()
    assert found, "scan found no credential writers"
    assert sorted(found - CREDENTIAL_WRITERS.keys()) == [], "unclassified credential writers"
    assert sorted(CREDENTIAL_WRITERS.keys() - found) == [], "stale CREDENTIAL_WRITERS entries"
    assert set(CREDENTIAL_WRITERS.values()) <= PROOFS


def _of(kind: str) -> list[str]:
    return sorted(n for n, proof in CREDENTIAL_WRITERS.items() if proof == kind) or ["<none>"]


@pytest.mark.parametrize("name", _of("actor"))
def test_actor_writers_use_the_action_policy(name: str) -> None:
    """Identity proof: actor writers go through the H1-02 role table (and the tenant sweep)."""
    assert name in services.ACTION_ROLES


@pytest.mark.parametrize("name", _of("oauth-provider"))
def test_oauth_writers_are_called_only_by_the_provider(name: str) -> None:
    """Identity proof: the MCP SDK checks client and PKCE before the provider calls these."""
    assert callers_outside_services(name) == {"engine/mcp/oauth.py"}


@pytest.mark.parametrize("name", _of("session"))
def test_session_writers_are_called_only_by_studio_consent(name: str) -> None:
    """Identity proof: Studio consent checks the session and CSRF token first (H1-05)."""
    assert callers_outside_services(name) == {"engine/api/consent.py"}


@pytest.mark.parametrize("name", _of("sign-in"))
def test_sign_in_writers_are_called_only_by_auth_routes(name: str) -> None:
    """Identity proof: sessions start after the password check and end with the session cookie."""
    assert callers_outside_services(name) == {"engine/api/routes_auth.py"}


@pytest.mark.parametrize("name", _of("operator"))
def test_operator_writers_are_unreachable_from_api_mcp_and_ui(name: str) -> None:
    """Identity proof: operator writers run from the CLI only (shell access is the proof)."""
    reachable = {
        path
        for path in callers_outside_services(name)
        if path.startswith(("engine/api/", "engine/mcp/")) or path == "app.py"
    }
    assert reachable == set()


def test_secret_writers_reject_a_wrong_secret(db_conn: psycopg.Connection[Any]) -> None:
    """Identity proof: a wrong token or password never succeeds."""
    assert services.verify_user_mcp_token(db_conn, raw_token="macy_pat_" + "0" * 40) is None
    with pytest.raises((PermissionError, LookupError, ValueError)):
        services.accept_workspace_invite(
            db_conn, token=INVITE_PROBE, email="x@example.com", password=PW_PROBE
        )
    assert {n for n, p in CREDENTIAL_WRITERS.items() if p == "secret"} == {
        "verify_user_mcp_token",
        "accept_workspace_invite",
    }


def test_first_boot_writer_refuses_once_a_workspace_exists(
    db_conn: psycopg.Connection[Any],
) -> None:
    """Identity proof: onboarding creates the first owner only on an empty install."""
    _owner_workspace(db_conn, "boot")
    with pytest.raises(PermissionError, match="already exists"):
        services.bootstrap_onboarding(
            db_conn,
            email=f"late-{uuid.uuid4().hex[:6]}@example.com",
            password=PW_PROBE,
            workspace_slug=f"late-{uuid.uuid4().hex[:6]}",
            workspace_name="Late",
        )


@pytest.mark.skip(reason="Capability enforcement in services is M16-01 (ADR-042).")
def test_disabled_capability_denies_its_actions() -> None:
    """Capability column (ADR-042): a disabled capability denies its actions before work."""
