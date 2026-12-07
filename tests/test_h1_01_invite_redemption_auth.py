"""H1-01 Red->Green tests: invite redemption authenticates existing accounts (ADR-037, #38)."""

from __future__ import annotations

import uuid
from typing import Any
from unittest.mock import MagicMock, patch

import psycopg
import pytest

import app as macy_app
from engine import db, services

PW_ATTACKER_CHOSEN = f"attacker-chosen-{uuid.uuid4().hex}"
PW_COADMIN = f"coadmin-{uuid.uuid4().hex}"
PW_CURRENT = f"current-{uuid.uuid4().hex}"
PW_EDITOR = f"editor-{uuid.uuid4().hex}"
PW_FRESH = f"fresh-{uuid.uuid4().hex}"
PW_OTHER = f"other-{uuid.uuid4().hex}"
PW_SESSION = f"session-{uuid.uuid4().hex}"
PW_UI_VICTIM = f"ui-victim-{uuid.uuid4().hex}"
PW_VICTIM_ORIGINAL = f"victim-original-{uuid.uuid4().hex}"


def _workspace_with_admin(conn: psycopg.Connection[Any], tag: str) -> dict[str, Any]:
    slug = f"ws-h1-{tag}-{uuid.uuid4().hex[:8]}"
    ws = services.create_workspace(conn, slug=slug, name=f"H1 {tag}")
    admin_email = f"admin-{tag}-{uuid.uuid4().hex[:6]}@example.com"
    res = services.add_workspace_owner(conn, workspace_slug=slug, email=admin_email)
    services.set_enabled_capabilities(
        conn,
        workspace_id=ws["workspace_id"],
        user_id=res["user"]["user_id"],
        enabled_capabilities=["core-compliance", "team-collab"],
    )
    return {
        "workspace_id": ws["workspace_id"],
        "admin_id": res["user"]["user_id"],
        "admin_email": admin_email,
    }


def _existing_user(conn: psycopg.Connection[Any], tag: str, password: str) -> dict[str, Any]:
    email = f"existing-{tag}-{uuid.uuid4().hex[:6]}@example.com"
    user = db.create_or_get_user(conn, email=email, name="Existing")
    services.set_local_password(conn, user_id=user["user_id"], password=password)
    return {"user_id": user["user_id"], "email": email}


def _password_hash(conn: psycopg.Connection[Any], email: str) -> str | None:
    row = db.get_user_auth_by_email(conn, email=email)
    assert row is not None
    return str(row["password_hash"]) if row["password_hash"] is not None else None


def _invite(conn: psycopg.Connection[Any], bed: dict[str, Any], email: str, role: str) -> str:
    created = services.create_workspace_invite(
        conn,
        workspace_id=bed["workspace_id"],
        actor_user_id=bed["admin_id"],
        email=email,
        role=role,
    )
    return str(created["token"])


def test_existing_account_without_proof_keeps_credentials(
    db_conn: psycopg.Connection[Any],
) -> None:
    """Slice 1: Token alone never overwrites an existing account's password."""
    bed = _workspace_with_admin(db_conn, "noproof")
    victim = _existing_user(db_conn, "noproof", PW_VICTIM_ORIGINAL)
    before = _password_hash(db_conn, victim["email"])
    token = _invite(db_conn, bed, victim["email"], "viewer")

    with pytest.raises(PermissionError, match="Sign in"):
        services.accept_workspace_invite(
            db_conn, token=token, email=victim["email"], password=PW_ATTACKER_CHOSEN
        )
    with pytest.raises(PermissionError, match="Sign in"):
        services.accept_workspace_invite(db_conn, token=token, email=victim["email"])

    assert _password_hash(db_conn, victim["email"]) == before
    assert (
        db.get_membership(db_conn, workspace_id=bed["workspace_id"], user_id=victim["user_id"])
        is None
    )
    # Invite stays pending for the rightful owner
    assert services.inspect_workspace_invite(db_conn, token=token)["email"] == victim["email"]


def test_existing_account_with_valid_proof_joins_without_credential_change(
    db_conn: psycopg.Connection[Any],
) -> None:
    """Slice 1: Current password or a matching signed-in email proves identity."""
    bed = _workspace_with_admin(db_conn, "proof")
    by_pw = _existing_user(db_conn, "bypw", PW_CURRENT)
    by_session = _existing_user(db_conn, "bysession", PW_SESSION)
    hash_pw = _password_hash(db_conn, by_pw["email"])
    hash_session = _password_hash(db_conn, by_session["email"])

    accepted = services.accept_workspace_invite(
        db_conn,
        token=_invite(db_conn, bed, by_pw["email"], "editor"),
        email=by_pw["email"],
        password=PW_CURRENT,
    )
    assert accepted["authenticated"] is True
    assert accepted["membership"]["role"] == "editor"
    assert _password_hash(db_conn, by_pw["email"]) == hash_pw

    via_session = services.accept_workspace_invite(
        db_conn,
        token=_invite(db_conn, bed, by_session["email"], "viewer"),
        email=by_session["email"],
        authenticated_email=by_session["email"].upper(),
    )
    assert via_session["authenticated"] is True
    assert via_session["membership"]["role"] == "viewer"
    assert _password_hash(db_conn, by_session["email"]) == hash_session

    # A signed-in session for a different email is not proof
    other = _existing_user(db_conn, "other", PW_OTHER)
    with pytest.raises(PermissionError, match="Sign in"):
        services.accept_workspace_invite(
            db_conn,
            token=_invite(db_conn, bed, other["email"], "viewer"),
            email=other["email"],
            authenticated_email=bed["admin_email"],
        )


def test_new_account_redeems_with_or_without_password(
    db_conn: psycopg.Connection[Any],
) -> None:
    """Slice 2: New emails still self-provision; authenticated flag reflects credentials."""
    bed = _workspace_with_admin(db_conn, "new")
    with_pw = f"new-pw-{uuid.uuid4().hex[:6]}@example.com"
    without_pw = f"new-oidc-{uuid.uuid4().hex[:6]}@example.com"

    acc = services.accept_workspace_invite(
        db_conn,
        token=_invite(db_conn, bed, with_pw, "editor"),
        email=with_pw,
        password=PW_FRESH,
    )
    assert acc["authenticated"] is True
    assert services.authenticate_local_user(db_conn, email=with_pw, password=PW_FRESH)

    acc2 = services.accept_workspace_invite(
        db_conn, token=_invite(db_conn, bed, without_pw, "viewer"), email=without_pw
    )
    assert acc2["authenticated"] is False
    assert acc2["membership"]["role"] == "viewer"


def test_redemption_never_demotes_existing_member(
    db_conn: psycopg.Connection[Any],
) -> None:
    """Slice 2: Existing higher role wins over a lower invited role (not only last admin)."""
    bed = _workspace_with_admin(db_conn, "demote")
    co_admin = _existing_user(db_conn, "coadmin", PW_COADMIN)
    editor = _existing_user(db_conn, "editor", PW_EDITOR)
    for user, role in ((co_admin, "admin"), (editor, "editor")):
        services.set_workspace_member_role(
            db_conn,
            workspace_id=bed["workspace_id"],
            actor_user_id=bed["admin_id"],
            target_user_id=user["user_id"],
            role=role,
        )

    kept_admin = services.accept_workspace_invite(
        db_conn,
        token=_invite(db_conn, bed, co_admin["email"], "viewer"),
        email=co_admin["email"],
        password=PW_COADMIN,
    )
    assert kept_admin["membership"]["role"] == "admin"

    kept_editor = services.accept_workspace_invite(
        db_conn,
        token=_invite(db_conn, bed, editor["email"], "viewer"),
        email=editor["email"],
        authenticated_email=editor["email"],
    )
    assert kept_editor["membership"]["role"] == "editor"


def _fake_streamlit(password: str) -> MagicMock:
    fake_st = MagicMock()
    fake_st.session_state = {}
    fake_st.query_params = MagicMock()
    fake_st.text_input.side_effect = ["Invitee", password]
    fake_st.form_submit_button.return_value = True
    return fake_st


def test_invite_view_opens_session_only_after_authentication(
    db_conn: psycopg.Connection[Any],
) -> None:
    """Slice 3: Streamlit invite view never opens a session for an unproven identity."""
    bed = _workspace_with_admin(db_conn, "ui")
    victim = _existing_user(db_conn, "uivictim", PW_UI_VICTIM)
    token = _invite(db_conn, bed, victim["email"], "viewer")

    fake_st = _fake_streamlit(PW_ATTACKER_CHOSEN)
    with (
        patch.object(macy_app, "st", fake_st),
        patch("app.auth.get_authenticated_email", return_value=None),
    ):
        macy_app._render_invite_acceptance(token)
    assert "local_auth_email" not in fake_st.session_state
    fake_st.error.assert_called()

    # Rightful owner signed in already: accepted, session stays theirs
    fake_ok = _fake_streamlit("")
    with (
        patch.object(macy_app, "st", fake_ok),
        patch("app.auth.get_authenticated_email", return_value=victim["email"]),
    ):
        macy_app._render_invite_acceptance(token)
    assert fake_ok.session_state["local_auth_email"] == victim["email"]
    assert fake_ok.session_state["active_workspace_id"] == str(bed["workspace_id"])

    # New account without a password joins but gets no local session
    new_email = f"ui-new-{uuid.uuid4().hex[:6]}@example.com"
    fake_new = _fake_streamlit("")
    with (
        patch.object(macy_app, "st", fake_new),
        patch("app.auth.get_authenticated_email", return_value=None),
    ):
        macy_app._render_invite_acceptance(_invite(db_conn, bed, new_email, "editor"))
    assert "local_auth_email" not in fake_new.session_state
