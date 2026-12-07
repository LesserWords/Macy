"""M13-02 Red->Green tests: Magic Invite Links, capability-gated Team UI, and CLI invite parity."""

from __future__ import annotations

import hashlib
import json
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import psycopg
import pytest

from engine import cli, db, services
from scripts import check_translations


def _seed_invite_workspace(conn: psycopg.Connection[Any], tag: str) -> dict[str, Any]:
    slug = f"ws-inv-{tag}-{uuid.uuid4().hex[:8]}"
    ws = services.create_workspace(conn, slug=slug, name=f"Invite WS {tag}")
    ws_id: uuid.UUID = ws["workspace_id"]
    admin_email = f"admin-{tag}-{uuid.uuid4().hex[:6]}@example.com"
    admin_res = services.add_workspace_owner(conn, workspace_slug=slug, email=admin_email)
    admin_id: uuid.UUID = admin_res["user"]["user_id"]
    services.set_enabled_capabilities(
        conn,
        workspace_id=ws_id,
        user_id=admin_id,
        enabled_capabilities=["core-compliance", "editorial-pipeline", "team-collab"],
    )
    return {
        "workspace_id": ws_id,
        "slug": slug,
        "admin_id": admin_id,
        "admin_email": admin_email,
    }


def test_workspace_invite_lifecycle_hashing_and_single_use_redemption(
    db_conn: psycopg.Connection[Any],
) -> None:
    """Slice 1: SHA-256 hashed single-use invite lifecycle + local PBKDF2 password setup."""
    bed = _seed_invite_workspace(db_conn, "life")
    ws_id = bed["workspace_id"]
    admin_id = bed["admin_id"]
    invitee_email = f"marketer-{uuid.uuid4().hex[:6]}@example.com"

    created = services.create_workspace_invite(
        db_conn,
        workspace_id=ws_id,
        actor_user_id=admin_id,
        email=invitee_email,
        role="editor",
        expires_in_days=7,
    )
    raw_token = str(created["token"])
    assert raw_token.startswith("macy_inv_")
    expected_hash = hashlib.sha256(raw_token.encode("utf-8")).hexdigest()

    # Raw token is never returned by list_workspace_invites, and DB stores SHA-256 hash only
    listed = services.list_workspace_invites(db_conn, workspace_id=ws_id, user_id=admin_id)
    assert len(listed) == 1
    assert "token" not in listed[0]
    assert "token_hash" not in listed[0]

    raw_row = db.get_workspace_invite_by_token_hash(db_conn, token_hash=expected_hash)
    assert raw_row is not None
    assert raw_row["token_hash"] == expected_hash

    # Public inspection succeeds before acceptance; unknown token fails closed
    inspected = services.inspect_workspace_invite(db_conn, token=raw_token)
    assert inspected["workspace_id"] == ws_id
    assert inspected["email"] == invitee_email
    assert inspected["role"] == "editor"

    bad_tok = f"macy_inv_missing_{uuid.uuid4().hex[:6]}"
    with pytest.raises(ValueError, match="Invalid or unknown invite"):
        services.inspect_workspace_invite(db_conn, token=bad_tok)

    # Mismatched email rejected with PermissionError
    wrong_pw = f"intruder-pw-{uuid.uuid4().hex[:8]}"
    with pytest.raises(PermissionError, match="does not match"):
        services.accept_workspace_invite(
            db_conn,
            token=raw_token,
            email="intruder@example.com",
            password=wrong_pw,
        )

    # Matching email + password redeems atomically and authenticates locally
    valid_pw = f"marketer-pw-{uuid.uuid4().hex[:8]}"
    accepted = services.accept_workspace_invite(
        db_conn,
        token=raw_token,
        email=invitee_email,
        password=valid_pw,
        name="Ana Marketer",
    )
    assert accepted["membership"]["role"] == "editor"
    auth_user = services.authenticate_local_user(db_conn, email=invitee_email, password=valid_pw)
    assert auth_user["email"] == invitee_email

    # Second redemption rejected (single-use)
    with pytest.raises(ValueError, match="already been accepted"):
        services.accept_workspace_invite(db_conn, token=raw_token, email=invitee_email)
    with pytest.raises(ValueError, match="already been accepted"):
        services.inspect_workspace_invite(db_conn, token=raw_token)


def test_invite_expiry_revocation_managed_conns_and_member_removal(
    db_conn: psycopg.Connection[Any],
) -> None:
    """Slice 1: Expiry, revocation, validation bounds, conn=None wrappers, and last-admin guard."""
    bed = _seed_invite_workspace(db_conn, "guards")
    ws_id = bed["workspace_id"]
    admin_id = bed["admin_id"]

    # Validation errors on email and expires_in_days
    with pytest.raises(ValueError, match="valid email"):
        services.create_workspace_invite(
            db_conn, workspace_id=ws_id, actor_user_id=admin_id, email="bad-email", role="editor"
        )
    with pytest.raises(ValueError, match="expires_in_days"):
        services.create_workspace_invite(
            db_conn,
            workspace_id=ws_id,
            actor_user_id=admin_id,
            email="ok@example.com",
            role="editor",
            expires_in_days=0,
        )

    # Managed conn=None round-trip for create -> inspect -> list -> revoke
    inv2_email = f"viewer-{uuid.uuid4().hex[:6]}@example.com"
    inv2 = services.create_workspace_invite(
        workspace_id=ws_id,
        actor_user_id=admin_id,
        email=inv2_email,
        role="viewer",
    )
    assert services.inspect_workspace_invite(token=inv2["token"])["email"] == inv2_email
    assert len(services.list_workspace_invites(workspace_id=ws_id, user_id=admin_id)) == 1

    revoked = services.revoke_workspace_invite(
        workspace_id=ws_id,
        actor_user_id=admin_id,
        invite_id=inv2["id"],
    )
    assert revoked["revoked_at"] is not None

    with pytest.raises(ValueError, match="revoked"):
        services.accept_workspace_invite(db_conn, token=inv2["token"], email=inv2_email)
    with pytest.raises(ValueError, match="not found or no longer pending"):
        services.revoke_workspace_invite(
            db_conn, workspace_id=ws_id, actor_user_id=admin_id, invite_id=inv2["id"]
        )

    # Expired invite fails closed
    exp_inv = services.create_workspace_invite(
        db_conn,
        workspace_id=ws_id,
        actor_user_id=admin_id,
        email=f"exp-{uuid.uuid4().hex[:6]}@example.com",
        role="editor",
    )
    with db_conn.cursor() as cur:
        cur.execute(
            "UPDATE workspace_invites SET expires_at = %(past)s WHERE id = %(id)s",
            {"past": datetime.now(UTC) - timedelta(hours=1), "id": exp_inv["id"]},
        )
    with pytest.raises(ValueError, match="expired"):
        services.inspect_workspace_invite(db_conn, token=exp_inv["token"])
    with pytest.raises(ValueError, match="expired"):
        services.accept_workspace_invite(db_conn, token=exp_inv["token"], email=exp_inv["email"])

    # Redeem a real editor via conn=None, inspect members, block editor from admin invite ops
    ed_email = f"ed-{uuid.uuid4().hex[:6]}@example.com"
    ed_inv = services.create_workspace_invite(
        workspace_id=ws_id, actor_user_id=admin_id, email=ed_email, role="editor"
    )
    ed_acc = services.accept_workspace_invite(token=ed_inv["token"], email=ed_email)
    editor_id: uuid.UUID = ed_acc["user"]["user_id"]

    members = services.list_workspace_members(workspace_id=ws_id, user_id=editor_id)
    assert len(members) == 2
    assert len(services.list_workspace_members(db_conn, workspace_id=ws_id, user_id=editor_id)) == 2

    with pytest.raises(PermissionError):
        services.create_workspace_invite(
            db_conn, workspace_id=ws_id, actor_user_id=editor_id, email="x@example.com"
        )
    with pytest.raises(PermissionError):
        services.list_workspace_invites(db_conn, workspace_id=ws_id, user_id=editor_id)
    with pytest.raises(PermissionError):
        services.remove_workspace_member(
            db_conn, workspace_id=ws_id, actor_user_id=editor_id, target_user_id=admin_id
        )

    # Last-admin protection on remove_workspace_member
    with pytest.raises(ValueError, match="last admin"):
        services.remove_workspace_member(
            db_conn, workspace_id=ws_id, actor_user_id=admin_id, target_user_id=admin_id
        )

    # Admin removes editor cleanly via conn=None; second removal returns False
    assert (
        services.remove_workspace_member(
            workspace_id=ws_id, actor_user_id=admin_id, target_user_id=editor_id
        )
        is True
    )
    assert (
        services.remove_workspace_member(
            db_conn, workspace_id=ws_id, actor_user_id=admin_id, target_user_id=editor_id
        )
        is False
    )


def test_cli_invite_subcommands_and_translations(
    db_conn: psycopg.Connection[Any],
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Slice 2: CLI `macy invite {create,list,revoke}` and translation completeness check."""
    assert check_translations.main() == 0
    capsys.readouterr()

    bed = _seed_invite_workspace(db_conn, "cli")
    slug = bed["slug"]
    admin_id = str(bed["admin_id"])
    target_email = f"cli-{uuid.uuid4().hex[:6]}@example.com"

    rc_create = cli.main(
        [
            "invite",
            "create",
            "--workspace",
            slug,
            "--email",
            target_email,
            "--role",
            "editor",
            "--user-id",
            admin_id,
            "--json",
        ]
    )
    assert rc_create == 0
    created_json = json.loads(capsys.readouterr().out)
    assert created_json["token"].startswith("macy_inv_")

    rc_list = cli.main(["invite", "list", "--workspace", slug, "--user-id", admin_id])
    assert rc_list == 0
    list_out = capsys.readouterr().out
    assert target_email in list_out

    rc_revoke = cli.main(
        ["invite", "revoke", str(created_json["id"]), "--workspace", slug, "--user-id", admin_id]
    )
    assert rc_revoke == 0
    capsys.readouterr()

    # Error exit code 1 when revoking already-revoked invite or invalid email
    rc_err = cli.main(
        ["invite", "revoke", str(created_json["id"]), "--workspace", slug, "--user-id", admin_id]
    )
    assert rc_err == 1

    rc_create_txt = cli.main(["invite", "create", "--workspace", slug, "--email", target_email])
    assert rc_create_txt == 0
    assert "?invite=macy_inv_" in capsys.readouterr().out
    assert cli.main(["invite", "list", "--workspace", slug, "--json"]) == 0
    capsys.readouterr()
    assert cli.main(["invite", "create", "--workspace", slug, "--email", "invalid"]) == 1
    assert cli.main(["invite", "list", "--workspace", "missing-ws-slug"]) == 1
